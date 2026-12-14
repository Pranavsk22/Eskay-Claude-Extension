// Reusable schema configuration & Markdown expansion validator for Node and Browser (MV3)
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.EskaySchemaValidator = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const FENCE_RE = /^\s*(```|~~~)/;
  const H2_RE = /^##\s+(.+?)\s*$/;
  const ANY_HEADING_RE = /^#{1,6}\s+(.+?)\s*$/;
  const BOLD_COLON_HEADER_RE = /^\*\*(.+?):?\*\*:?\s*$/;

  function isValidUnitThreshold(value) {
    return typeof value === 'number' && !Number.isNaN(value) && value > 0 && value < 1;
  }

  function validateSchemaPack(pack) {
    const errors = [];
    if (!pack || typeof pack !== 'object') {
      return ['Schema pack root must be a JSON object.'];
    }

    const globalsCfg = pack.global_defaults;
    if (!globalsCfg || typeof globalsCfg !== 'object') {
      return ['Missing `global_defaults` object.'];
    }

    for (const key of ['domain_confidence_threshold', 'ambiguity_threshold']) {
      if (!isValidUnitThreshold(globalsCfg[key])) {
        errors.push(`global_defaults.${key} must be a number in (0, 1); got ${globalsCfg[key]}`);
      }
    }

    const domains = pack.domains;
    if (!domains || typeof domains !== 'object' || Object.keys(domains).length === 0) {
      errors.push('Missing or empty `domains` object.');
      return errors;
    }

    if (!domains[globalsCfg.fallback_domain_id]) {
      errors.push(`Fallback domain "${globalsCfg.fallback_domain_id}" missing from domains.`);
    }

    for (const [domainId, dom] of Object.entries(domains)) {
      if (dom.schema_id !== domainId) {
        errors.push(`Domain "${domainId}" schema_id mismatch: ${dom.schema_id}`);
      }

      if (typeof dom.domain_confidence_threshold !== 'number' ||
          (!dom.is_fallback && !isValidUnitThreshold(dom.domain_confidence_threshold))) {
        errors.push(`${domainId}.domain_confidence_threshold invalid: ${dom.domain_confidence_threshold}`);
      }

      if (!isValidUnitThreshold(dom.ambiguity_threshold)) {
        errors.push(`${domainId}.ambiguity_threshold must be in (0, 1); got ${dom.ambiguity_threshold}`);
      }

      if (!Array.isArray(dom.sections) || dom.sections.length < 2) {
        errors.push(`Domain "${domainId}" must define at least 2 ordered sections.`);
      } else {
        const seenIds = new Set();
        const seenLabels = new Set();
        for (const sec of dom.sections) {
          if (!sec.id || !sec.header_label) {
            errors.push(`Domain "${domainId}" has section missing id or header_label.`);
          }
          if (seenIds.has(sec.id) || seenLabels.has(sec.header_label)) {
            errors.push(`Domain "${domainId}" has duplicate section "${sec.id}" / "${sec.header_label}".`);
          }
          seenIds.add(sec.id);
          seenLabels.add(sec.header_label);
          if (!Number.isInteger(sec.min_lines ?? 1) || (sec.min_lines ?? 1) < 1) {
            errors.push(`Domain "${domainId}" section "${sec.id}" min_lines must be >= 1.`);
          }
        }
      }

      if (!Array.isArray(dom.high_impact_slots) || dom.high_impact_slots.length === 0) {
        errors.push(`Domain "${domainId}" must define non-empty high_impact_slots.`);
      } else {
        for (const slot of dom.high_impact_slots) {
          for (const req of ['slot_id', 'label', 'default_assumption', 'fallback_question']) {
            if (!String(slot[req] || '').trim()) {
              errors.push(`Domain "${domainId}" slot missing "${req}".`);
            }
          }
        }
      }
    }

    return errors;
  }

  function extractSections(text, expectedLabels, strict) {
    const errors = [];
    const entries = [];
    const expectedSet = new Set(expectedLabels);
    const expectedLowerMap = new Map(expectedLabels.map((lbl) => [lbl.toLowerCase(), lbl]));

    let inFence = false;
    let fenceMarker = '';
    let currentLabel = null;
    const preambleLines = [];

    const lines = String(text).split(/\r?\n/);
    lines.forEach((rawLine, idx) => {
      const lineNo = idx + 1;
      const stripped = rawLine.trim();

      const fenceMatch = rawLine.match(FENCE_RE);
      if (fenceMatch) {
        const marker = fenceMatch[1];
        if (!inFence) {
          inFence = true;
          fenceMarker = marker;
        } else if (marker === fenceMarker) {
          inFence = false;
          fenceMarker = '';
        }
        if (currentLabel !== null) {
          entries[entries.length - 1].lines.push(rawLine);
        } else if (stripped) {
          preambleLines.push(stripped);
        }
        return;
      }

      if (!inFence) {
        const h2Match = stripped.match(H2_RE);
        if (h2Match) {
          const candidate = h2Match[1].trim();
          if (strict && candidate.endsWith(':')) {
            errors.push(`Line ${lineNo}: trailing colon not allowed in canonical H2 header "${stripped}".`);
          }
          let candidateClean = candidate.replace(/:+$/, '').trim();
          if (!strict && expectedLowerMap.has(candidateClean.toLowerCase())) {
            candidateClean = expectedLowerMap.get(candidateClean.toLowerCase());
          }
          currentLabel = candidateClean;
          entries.push({ label: candidateClean, lines: [] });
          return;
        }

        if (strict) {
          const anyH = stripped.match(ANY_HEADING_RE);
          if (anyH) {
            const hText = anyH[1].replace(/:+$/, '').trim();
            if (expectedLowerMap.has(hText.toLowerCase())) {
              errors.push(
                `Line ${lineNo}: section "${hText}" must use canonical "## " (H2) heading, got "${stripped}".`
              );
              return;
            }
          }
          const boldH = stripped.match(BOLD_COLON_HEADER_RE);
          if (boldH) {
            const bText = boldH[1].replace(/:+$/, '').trim();
            if (expectedLowerMap.has(bText.toLowerCase())) {
              errors.push(
                `Line ${lineNo}: bold header "${stripped}" is not canonical; expected "## ${expectedLowerMap.get(bText.toLowerCase())}".`
              );
              return;
            }
          }
        }
      }

      if (currentLabel !== null) {
        entries[entries.length - 1].lines.push(rawLine);
      } else if (stripped) {
        preambleLines.push(stripped);
      }
    });

    if (preambleLines.length > 0) {
      errors.push(`Unexpected text before first section header "${expectedLabels[0]}".`);
    }

    const parsedPairs = entries.map((e) => [e.label, e.lines.join('\n').trim()]);
    if (!strict) {
      for (const [lbl] of parsedPairs) {
        if (!expectedSet.has(lbl)) {
          errors.push(`Unexpected section header "${lbl}".`);
        }
      }
    }

    return { parsedPairs, errors };
  }

  function validateExpansion(text, domainId, schemaPack, options = {}) {
    const strict = options.strict !== undefined ? Boolean(options.strict) : true;
    const domains = schemaPack && schemaPack.domains ? schemaPack.domains : {};

    if (!domains[domainId]) {
      return { valid: false, errors: [`Unknown domain_id "${domainId}".`], parsedSections: {} };
    }

    const dom = domains[domainId];
    if (!dom.enabled) {
      return { valid: false, errors: [`Domain "${domainId}" is currently disabled.`], parsedSections: {} };
    }

    if (typeof text !== 'string' || !text.trim()) {
      return { valid: false, errors: ['Expansion output is empty.'], parsedSections: {} };
    }

    const expectedLabels = dom.sections.map((s) => s.header_label);
    const minLinesMap = new Map(dom.sections.map((s) => [s.header_label, s.min_lines || 1]));
    const idMap = new Map(dom.sections.map((s) => [s.header_label, s.id]));

    const { parsedPairs, errors: parseErrors } = extractSections(text, expectedLabels, strict);
    const errors = [...parseErrors];
    const seenLabels = [];
    const parsedMap = new Map();

    for (const [label, body] of parsedPairs) {
      if (!idMap.has(label)) {
        if (strict) errors.push(`Unexpected or non-canonical section header "${label}".`);
        continue;
      }
      if (parsedMap.has(label)) {
        errors.push(`Duplicate section header "${label}".`);
        continue;
      }
      seenLabels.push(label);
      parsedMap.set(label, body);

      const nonEmptyLines = body.split(/\r?\n/).filter((ln) => ln.trim().length > 0);
      const reqLines = minLinesMap.get(label) || 1;
      if (nonEmptyLines.length < reqLines) {
        errors.push(`Section "${label}" body has ${nonEmptyLines.length} line(s); requires >= ${reqLines}.`);
      }
    }

    const missing = expectedLabels.filter((lbl) => !parsedMap.has(lbl));
    if (missing.length > 0) {
      errors.push(`Missing required section(s): ${missing.join(', ')}`);
    } else if (
      seenLabels.length !== expectedLabels.length ||
      seenLabels.some((lbl, idx) => lbl !== expectedLabels[idx])
    ) {
      errors.push(
        `Section ordering mismatch. Expected [${expectedLabels.join(', ')}], got [${seenLabels.join(', ')}].`
      );
    }

    const parsedSections = {};
    for (const [lbl, body] of parsedMap.entries()) {
      if (idMap.has(lbl)) parsedSections[idMap.get(lbl)] = body;
    }

    return { valid: errors.length === 0, errors, parsedSections };
  }

  function selectDomainWithFallback(scores, schemaPack) {
    const globalsCfg = schemaPack.global_defaults;
    const domains = schemaPack.domains;
    const fallbackId = globalsCfg.fallback_domain_id;
    const tieEps = typeof globalsCfg.multi_domain_tie_epsilon === 'number' ? globalsCfg.multi_domain_tie_epsilon : 0.03;
    const tieOrder = Array.isArray(globalsCfg.multi_domain_tie_break_order)
      ? globalsCfg.multi_domain_tie_break_order
      : [];

    const candidates = [];
    for (const [domId, score] of Object.entries(scores || {})) {
      const domCfg = domains[domId];
      if (!domCfg || !domCfg.enabled || domCfg.is_fallback) continue;
      const threshold =
        typeof domCfg.domain_confidence_threshold === 'number'
          ? domCfg.domain_confidence_threshold
          : globalsCfg.domain_confidence_threshold;
      if (score >= threshold) {
        candidates.push([domId, Number(score)]);
      }
    }

    if (candidates.length === 0) return fallbackId;

    const maxScore = Math.max(...candidates.map(([, s]) => s));
    const topTied = new Set(candidates.filter(([, s]) => maxScore - s <= tieEps).map(([id]) => id));
    for (const domId of tieOrder) {
      if (topTied.has(domId)) return domId;
    }

    candidates.sort((a, b) => b[1] - a[1]);
    return candidates[0][0];
  }

  return {
    validateSchemaPack,
    validateExpansion,
    selectDomainWithFallback
  };
});
