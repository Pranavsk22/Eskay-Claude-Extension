// Deterministic Mock Inference Adapter conforming to Docs/INFERENCE_CONTRACT.md.
// Enables parallel UI, Ambiguity Gate, and Personalization development (ESK-011..017)
// prior to final INT8 ONNX model weights (ESK-010).
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(
      require('fs'),
      require('path'),
      require('../../schemas/schema_validator')
    );
  } else {
    root.EskayMockInferenceAdapter = factory(null, null, root.EskaySchemaValidator || null);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (fs, path, schemaValidator) {
  'use strict';

  let cachedDefaultSchemaPack = null;

  function loadDefaultSchemaPack() {
    if (cachedDefaultSchemaPack) return cachedDefaultSchemaPack;
    if (fs && path) {
      const schemaPath = path.resolve(__dirname, '../../schemas/schemas.v1.json');
      cachedDefaultSchemaPack = JSON.parse(fs.readFileSync(schemaPath, 'utf8'));
      return cachedDefaultSchemaPack;
    }
    throw new Error('schemaPack must be passed explicitly in browser environments.');
  }

  function clamp(val, min, max) {
    return Math.min(max, Math.max(min, val));
  }

  function validateManifest(manifestOrNull) {
    if (!manifestOrNull || typeof manifestOrNull !== 'object') {
      return {
        ok: false,
        errorCode: 'MODEL_MANIFEST_MISSING',
        message: 'model_manifest.json is missing or unreadable; use mock adapter or Full-Power Mode.',
        recoverableWithFallback: true
      };
    }

    const requiredTop = [
      'manifest_version',
      'model_pack_version',
      'schema_pack_version',
      'architecture',
      'quantization',
      'tokenizer',
      'components'
    ];
    for (const key of requiredTop) {
      if (!manifestOrNull[key]) {
        return {
          ok: false,
          errorCode: 'INVALID_MANIFEST',
          message: `model_manifest.json missing required field "${key}".`,
          recoverableWithFallback: true
        };
      }
    }

    if (!manifestOrNull.tokenizer.file || !manifestOrNull.tokenizer.type) {
      return {
        ok: false,
        errorCode: 'INVALID_MANIFEST',
        message: 'model_manifest.json tokenizer block must define "type" and "file".',
        recoverableWithFallback: true
      };
    }

    const comps = manifestOrNull.components;
    if (typeof comps !== 'object' || Object.keys(comps).length === 0) {
      return {
        ok: false,
        errorCode: 'INVALID_MANIFEST',
        message: 'model_manifest.json must declare at least one model component.',
        recoverableWithFallback: true
      };
    }

    for (const [compName, comp] of Object.entries(comps)) {
      if (!comp || !comp.file || !Array.isArray(comp.input_names) || !Array.isArray(comp.output_names)) {
        return {
          ok: false,
          errorCode: 'INVALID_MANIFEST',
          message: `Component "${compName}" in model_manifest.json is missing file/input_names/output_names.`,
          recoverableWithFallback: true
        };
      }
    }

    return { ok: true, manifest: manifestOrNull };
  }

  function scoreDomains(text) {
    const lower = text.toLowerCase();
    const rules = {
      creative_concept: /\b(game|dragon|ikran|avatar|rpg|3d|unity|unreal|gameplay|boss|story|world|app concept|prototype|combat|character|level)\b/g,
      software_requirements: /\b(api|service|backend|frontend|database|postgres|redis|microservice|auth|oauth|webhook|latency|sla|endpoint|srs|architecture|schema|docker|kubernetes)\b/g,
      marketing_content: /\b(marketing|campaign|launch|copy|headline|landing page|audience|cta|conversion|linkedin|newsletter|ad|brand|seo|funnel|growth)\b/g,
      research_framing: /\b(research|hypothesis|experiment|ablation|baseline|evaluation|dataset|benchmark|literature|methodology|statistical|wilcoxon|kappa)\b/g
    };

    const rawScores = {};
    for (const [domId, regex] of Object.entries(rules)) {
      const matches = lower.match(regex) || [];
      const uniqueCount = new Set(matches).size;
      // Map keyword density deterministically into [0.05, 0.94]
      rawScores[domId] = uniqueCount === 0 ? 0.08 : Number(Math.min(0.94, 0.42 + uniqueCount * 0.14).toFixed(4));
    }
    return rawScores;
  }

  function detectFilledSlots(text, domainCfg, domainDefaultSlots) {
    const lower = text.toLowerCase();
    const slotPatterns = {
      target_platform_engine: /\b(pc|console|ps5|xbox|mobile|ios|android|web|unreal|ue5|unity|godot)\b/,
      tone_visual_style: /\b(photorealistic|stylized|pixel|anime|cinematic|dark|gritty|cartoon|low-poly|high graphics)\b/,
      experience_scope_mode: /\b(single[- ]player|multiplayer|co-op|open[- ]world|vertical slice|prototype|arena)\b/,
      tech_stack_runtime: /\b(python|fastapi|django|node|typescript|react|go|rust|java|postgres|redis|aws|docker)\b/,
      scale_latency_sla: /\b(\d+\s*ms|rps|req\/s|qps|users|uptime|99\.\d|latency|throughput|scale)\b/,
      auth_data_constraints: /\b(oauth|jwt|rbac|pii|gdpr|hipaa|encryption|tls|hmac|auth|compliance)\b/,
      target_audience_persona: /\b(developers|engineers|b2b|saas|founders|students|consumers|buyers|enterprise)\b/,
      distribution_channel: /\b(landing page|linkedin|twitter|x thread|email|newsletter|blog|youtube|tiktok|instagram)\b/,
      brand_voice_cta: /\b(tone|voice|playful|authoritative|pragmatic|cta|sign[- ]up|download|book a demo)\b/,
      hypothesis_baselines: /\b(hypothesis|baseline|compare|vs\.?|versus|outperform)\b/,
      evaluation_metrics_dataset: /\b(dataset|corpus|benchmark|accuracy|f1|latency|human eval|p-value|kappa)\b/,
      audience_and_purpose: /\b(for beginners|for executives|for students|team|personal|production|study)\b/,
      desired_output_format: /\b(table|checklist|bullets|bulleted|markdown|json|step[- ]by[- ]step|report|plan)\b/
    };

    const slots = domainCfg.high_impact_slots || [];
    const defaults = domainDefaultSlots || {};
    const missingSlots = [];
    let coveredCount = 0;

    slots.forEach((slot, idx) => {
      const hasDefault = Boolean(defaults[slot.slot_id]);
      const pat = slotPatterns[slot.slot_id];
      const matched = Boolean(pat && pat.test(lower));
      if (hasDefault || matched) {
        coveredCount += 1;
      } else {
        missingSlots.push({
          slotId: slot.slot_id,
          label: slot.label,
          confidence: 0.18,
          expectedInfoGain: Number((0.90 - idx * 0.12).toFixed(2))
        });
      }
    });

    const total = Math.max(1, slots.length);
    const ambiguityScore = Number(clamp(coveredCount / total, 0.05, 0.98).toFixed(4));
    return { ambiguityScore, missingSlots };
  }

  function validateInputText(rawInput, maxChars) {
    if (typeof rawInput !== 'string' || !rawInput.trim()) {
      return {
        ok: false,
        errorCode: 'EMPTY_INPUT',
        message: 'Input prompt cannot be empty.',
        recoverableWithFallback: false,
        backendUsed: 'mock'
      };
    }
    if (rawInput.length > maxChars) {
      return {
        ok: false,
        errorCode: 'INPUT_TOO_LONG',
        message: `Input exceeds maximum length of ${maxChars} characters (received ${rawInput.length}).`,
        recoverableWithFallback: false,
        backendUsed: 'mock'
      };
    }
    return null;
  }

  function classifyAndScoreAmbiguity(rawInput, options = {}) {
    const start = Date.now();
    const schemaPack = options.schemaPack || loadDefaultSchemaPack();
    const maxChars = options.maxInputChars ?? schemaPack.global_defaults.max_input_chars ?? 1000;
    const inputErr = validateInputText(rawInput, maxChars);
    if (inputErr) return inputErr;

    const domainScores = scoreDomains(rawInput);
    let domainId = 'generic';
    if (schemaValidator && typeof schemaValidator.selectDomainWithFallback === 'function') {
      domainId = schemaValidator.selectDomainWithFallback(domainScores, schemaPack);
    } else {
      const threshold = schemaPack.global_defaults.domain_confidence_threshold;
      let bestId = 'generic';
      let bestScore = -1;
      for (const [id, score] of Object.entries(domainScores)) {
        if (schemaPack.domains[id]?.enabled && score >= threshold && score > bestScore) {
          bestScore = score;
          bestId = id;
        }
      }
      domainId = bestId;
    }

    const domainCfg = schemaPack.domains[domainId];
    const domainConfidence =
      domainId === 'generic'
        ? Number((1 - Math.max(...Object.values(domainScores)) * 0.4).toFixed(4))
        : domainScores[domainId];

    const userProfile = options.userProfile || {};
    const offset = typeof userProfile.ambiguityThresholdOffset === 'number' ? userProfile.ambiguityThresholdOffset : 0;
    const baseThreshold = domainCfg.ambiguity_threshold ?? schemaPack.global_defaults.ambiguity_threshold;
    const effectiveThreshold = Number(clamp(baseThreshold + offset, 0.25, 0.90).toFixed(4));
    const domainDefaults = (userProfile.domainDefaultSlots && userProfile.domainDefaultSlots[domainId]) || {};

    const { ambiguityScore, missingSlots } = detectFilledSlots(rawInput, domainCfg, domainDefaults);
    const isAmbiguous = ambiguityScore < effectiveThreshold && missingSlots.length > 0;

    let clarifyingQuestion = null;
    if (isAmbiguous) {
      const topSlotCfg = (domainCfg.high_impact_slots || []).find(
        (s) => s.slot_id === missingSlots[0].slotId
      );
      clarifyingQuestion = topSlotCfg
        ? topSlotCfg.fallback_question
        : 'Could you clarify your target constraints or preferred output details?';
    }

    return {
      ok: true,
      domainId,
      domainConfidence,
      domainScores,
      isAmbiguous,
      ambiguityScore,
      effectiveThreshold,
      missingSlots,
      clarifyingQuestion,
      latencyMs: Math.max(1, Date.now() - start),
      backendUsed: 'mock'
    };
  }

  function buildSectionContent(sectionCfg, rawInput, domainCfg, clarificationAnswer, verbosity) {
    const cleanInput = rawInput.trim();
    const hasClarification = typeof clarificationAnswer === 'string' && clarificationAnswer.trim().length > 0;
    const defaultsText = (domainCfg.high_impact_slots || [])
      .map((s) => `${s.label}: ${s.default_assumption}`)
      .join('; ');

    const contextNote = hasClarification
      ? `User clarification applied: "${clarificationAnswer.trim()}".`
      : `Applied schema defaults (${defaultsText}).`;

    const baseLine = `${sectionCfg.description} Tailored to request: "${cleanInput}".`;
    if (verbosity === 'concise') {
      return `${baseLine} (${hasClarification ? clarificationAnswer.trim() : 'Standard defaults'}).`;
    }
    if (verbosity === 'detailed') {
      return [
        `- ${baseLine}`,
        `- Alignment context: ${contextNote}`,
        `- Deliverable focus: Provide concrete, actionable criteria with clear edge-case coverage for ${sectionCfg.header_label.toLowerCase()}.`
      ].join('\n');
    }
    return `${baseLine}\n${contextNote}`;
  }

  function expandPrompt(request = {}) {
    const start = Date.now();
    const schemaPack = request.schemaPack || loadDefaultSchemaPack();
    const maxChars = request.maxInputChars ?? schemaPack.global_defaults.max_input_chars ?? 1000;
    const inputErr = validateInputText(request.rawInput, maxChars);
    if (inputErr) return inputErr;

    const domainId = request.domainId || schemaPack.global_defaults.fallback_domain_id;
    const domainCfg = schemaPack.domains && schemaPack.domains[domainId];
    if (!domainCfg || !domainCfg.enabled) {
      return {
        ok: false,
        errorCode: 'UNKNOWN_OR_DISABLED_DOMAIN',
        message: `Domain "${domainId}" is unknown or disabled in schemaPack.`,
        recoverableWithFallback: false,
        backendUsed: 'mock'
      };
    }

    const clarificationAnswer = request.clarificationAnswer ?? null;
    const usedDefaults = !(typeof clarificationAnswer === 'string' && clarificationAnswer.trim().length > 0);
    const verbosityOverrides = request.verbosityOverrides || {};

    const sections = domainCfg.sections.map((sec) => {
      const verbosity = verbosityOverrides[sec.id] || sec.default_verbosity || 'normal';
      const content = buildSectionContent(sec, request.rawInput, domainCfg, clarificationAnswer, verbosity);
      return {
        id: sec.id,
        header: sec.header_label,
        content
      };
    });

    const rawMarkdown = sections.map((s) => `## ${s.header}\n${s.content}`).join('\n\n');
    const tokensGenerated = rawMarkdown.split(/\s+/).filter(Boolean).length;

    return {
      ok: true,
      domainId,
      usedDefaults,
      sections,
      rawMarkdown,
      latencyMs: Math.max(2, Date.now() - start),
      tokensGenerated,
      backendUsed: 'mock'
    };
  }

  return {
    validateManifest,
    classifyAndScoreAmbiguity,
    expandPrompt
  };
});
