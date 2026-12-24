// panelCore.js - Pure, modular UI state & validation logic for Eskay v3 Side Panel (ESK-012 + ESK-013).
// UMD module supporting both Node.js unit tests and MV3 browser extension pages.
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.EskayPanelCore = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const DEFAULT_MAX_INPUT_CHARS = 1000;
  const DEFAULT_DEBOUNCE_MS = 250;

  function getMaxInputChars(schemaPack) {
    const raw = schemaPack && schemaPack.global_defaults && schemaPack.global_defaults.max_input_chars;
    return typeof raw === 'number' && Number.isInteger(raw) && raw > 0 ? raw : DEFAULT_MAX_INPUT_CHARS;
  }

  function validatePromptInput(text, maxChars = DEFAULT_MAX_INPUT_CHARS) {
    const limit = typeof maxChars === 'number' && maxChars > 0 ? maxChars : DEFAULT_MAX_INPUT_CHARS;
    const str = typeof text === 'string' ? text : '';
    const length = str.length;

    if (!str.trim()) {
      return {
        valid: false,
        errorCode: 'EMPTY_INPUT',
        message: 'Enter a prompt idea before expanding.',
        length,
        maxChars: limit,
        overflow: 0
      };
    }

    if (length > limit) {
      const overflow = length - limit;
      return {
        valid: false,
        errorCode: 'INPUT_TOO_LONG',
        message: `Input exceeds the ${limit.toLocaleString()} character limit by ${overflow.toLocaleString()} character${overflow === 1 ? '' : 's'}.`,
        length,
        maxChars: limit,
        overflow
      };
    }

    return {
      valid: true,
      errorCode: null,
      message: '',
      length,
      maxChars: limit,
      overflow: 0
    };
  }

  function applyPasteWithLimit(currentText, selectionStart, selectionEnd, pastedText, maxChars = DEFAULT_MAX_INPUT_CHARS) {
    const limit = typeof maxChars === 'number' && maxChars > 0 ? maxChars : DEFAULT_MAX_INPUT_CHARS;
    const base = typeof currentText === 'string' ? currentText : '';
    const pasted = typeof pastedText === 'string' ? pastedText : '';
    const start = Math.max(0, Math.min(base.length, Number.isInteger(selectionStart) ? selectionStart : base.length));
    const end = Math.max(start, Math.min(base.length, Number.isInteger(selectionEnd) ? selectionEnd : start));

    const before = base.slice(0, start);
    const after = base.slice(end);
    const available = Math.max(0, limit - before.length - after.length);

    if (pasted.length <= available) {
      return {
        nextText: before + pasted + after,
        cursorPosition: start + pasted.length,
        truncated: false,
        pastedLength: pasted.length,
        keptLength: pasted.length,
        droppedLength: 0,
        warning: ''
      };
    }

    const kept = pasted.slice(0, available);
    const droppedLength = pasted.length - kept.length;
    const warning = available === 0
      ? `Paste ignored: input is already at the ${limit.toLocaleString()}-character limit (${pasted.length.toLocaleString()} characters pasted).`
      : `Pasted text exceeded the ${limit.toLocaleString()}-character limit (${pasted.length.toLocaleString()} characters pasted). Kept ${kept.length.toLocaleString()} and dropped ${droppedLength.toLocaleString()}.`;

    return {
      nextText: before + kept + after,
      cursorPosition: start + kept.length,
      truncated: true,
      pastedLength: pasted.length,
      keptLength: kept.length,
      droppedLength,
      warning
    };
  }

  function computeSectionEditDiff(sectionId, originalText, currentText) {
    const before = typeof originalText === 'string' ? originalText : '';
    const after = typeof currentText === 'string' ? currentText : '';
    const beforeLength = before.length;
    const afterLength = after.length;

    if (before === after) {
      return {
        sectionId,
        beforeLength,
        afterLength,
        editRatio: 0
      };
    }

    // O(n) common prefix/suffix diff ratio capturing both length changes and same-length edits.
    const minLen = Math.min(beforeLength, afterLength);
    let prefix = 0;
    while (prefix < minLen && before.charCodeAt(prefix) === after.charCodeAt(prefix)) {
      prefix += 1;
    }

    let suffix = 0;
    const maxSuffix = minLen - prefix;
    while (
      suffix < maxSuffix &&
      before.charCodeAt(beforeLength - 1 - suffix) === after.charCodeAt(afterLength - 1 - suffix)
    ) {
      suffix += 1;
    }

    const changedSpan = Math.max(beforeLength - prefix - suffix, afterLength - prefix - suffix);
    const denom = Math.max(1, beforeLength, afterLength);
    const editRatio = Number((changedSpan / denom).toFixed(4));

    return {
      sectionId,
      beforeLength,
      afterLength,
      editRatio
    };
  }

  function formatSectionsToMarkdown(domainId, sectionsById, schemaPack) {
    const domainCfg = schemaPack && schemaPack.domains && schemaPack.domains[domainId];
    if (!domainCfg || !Array.isArray(domainCfg.sections)) {
      throw new Error(`Unknown domain "${domainId}" in schemaPack.`);
    }

    const contentMap = sectionsById instanceof Map ? sectionsById : new Map(Object.entries(sectionsById || {}));
    return domainCfg.sections
      .map((sec) => {
        const raw = contentMap.has(sec.id) ? String(contentMap.get(sec.id) ?? '') : '';
        const normalized = raw.replace(/\r\n/g, '\n').trimEnd();
        return `## ${sec.header_label}\n${normalized}`;
      })
      .join('\n\n');
  }

  function buildExportFilename(domainId) {
    const safe = String(domainId || 'generic').toLowerCase().replace(/[^a-z0-9_-]+/g, '-').replace(/^-+|-+$/g, '') || 'generic';
    return `eskay-prompt-${safe}.md`;
  }

  function createPanelController(config) {
    const {
      adapter,
      schemaPack,
      validator = null,
      schemaSelector = null,
      ambiguityGate = null,
      personalizationOffset = 0,
      debounceMs = DEFAULT_DEBOUNCE_MS,
      nowFn = () => Date.now(),
      onStateChange = () => {},
      onSectionEdit = () => {}
    } = config || {};

    if (!adapter || typeof adapter.classifyAndScoreAmbiguity !== 'function' || typeof adapter.expandPrompt !== 'function') {
      throw new Error('createPanelController requires an adapter implementing classifyAndScoreAmbiguity and expandPrompt.');
    }
    if (!schemaPack || typeof schemaPack !== 'object' || !schemaPack.domains) {
      throw new Error('createPanelController requires an explicit schemaPack object.');
    }

    const maxChars = getMaxInputChars(schemaPack);
    let lastTriggerAt = 0;

    const state = {
      rawInput: '',
      status: 'idle', // idle | loading | awaiting_clarification | ready | error
      inFlight: false,
      maxChars,
      domainId: null,
      domainDisplayName: '',
      domainShortLabel: '',
      domainConfidence: null,
      domainUsedFallback: false,
      domainIsManualOverride: false,
      manualOverrideId: null,
      backendUsed: null,
      sections: [],
      error: null,
      validationWarning: '',
      schemaValid: null,
      generationCount: 0,
      lastLatencyMs: null,
      // ESK-013 Ambiguity Gate state
      pendingQuestion: null,
      pendingMissingSlots: [],
      clarificationQuestion: null,
      clarificationAnswer: null,
      clarificationError: '',
      usedDefaults: true,
      gateStatus: 'idle',
      ambiguityScore: null,
      effectiveThreshold: null,
      questionTurnsUsed: 0
    };

    function syncGateSnapshot() {
      if (!ambiguityGate || typeof ambiguityGate.getState !== 'function') return;
      const g = ambiguityGate.getState();
      state.gateStatus = g.status;
      state.pendingQuestion = g.pendingQuestion;
      state.pendingMissingSlots = g.pendingMissingSlots;
      state.clarificationQuestion = g.clarificationQuestion;
      state.clarificationAnswer = g.clarificationAnswer;
      state.usedDefaults = g.usedDefaults;
      state.ambiguityScore = g.ambiguityScore;
      state.effectiveThreshold = g.effectiveThreshold;
      state.questionTurnsUsed = g.questionTurnsUsed;
    }

    function clearGateState() {
      if (ambiguityGate && typeof ambiguityGate.reset === 'function') {
        ambiguityGate.reset();
      }
      state.pendingQuestion = null;
      state.pendingMissingSlots = [];
      state.clarificationQuestion = null;
      state.clarificationAnswer = null;
      state.clarificationError = '';
      state.usedDefaults = true;
      state.gateStatus = 'idle';
      state.ambiguityScore = null;
      state.effectiveThreshold = null;
      state.questionTurnsUsed = 0;
    }

    function getSnapshot() {
      return {
        ...state,
        pendingMissingSlots: state.pendingMissingSlots.map((s) => ({ ...s })),
        sections: state.sections.map((s) => ({
          ...s,
          editDiff: s.editDiff ? { ...s.editDiff } : null
        }))
      };
    }

    function emitState() {
      onStateChange(getSnapshot());
    }

    function setRawInput(nextText) {
      const normalized = typeof nextText === 'string' ? nextText : '';
      const changed = normalized !== state.rawInput;
      state.rawInput = normalized;

      if (changed) {
        // ESK-013 edge case: reset gate cleanly when user edits raw input so stale questions never pair with new prompts.
        clearGateState();
        if (state.status === 'awaiting_clarification') {
          state.status = state.sections.length > 0 ? 'ready' : 'idle';
        }
      }

      if (state.status === 'error' && state.error && (state.error.errorCode === 'EMPTY_INPUT' || state.error.errorCode === 'INPUT_TOO_LONG')) {
        state.error = null;
        state.status = state.sections.length > 0 ? 'ready' : 'idle';
      }
      emitState();
    }

    function applyResolvedDomain(resolved) {
      state.domainId = resolved.domainId;
      state.domainDisplayName = resolved.displayName;
      state.domainShortLabel = resolved.shortLabel || (resolved.usedFallback ? 'Generic' : resolved.displayName);
      state.domainConfidence = typeof resolved.domainConfidence === 'number' ? resolved.domainConfidence : null;
      state.domainUsedFallback = Boolean(resolved.usedFallback);
      state.domainIsManualOverride = Boolean(resolved.isManualOverride);
    }

    async function executeExpand({ domainId, clarificationQuestion, clarificationAnswer, usedDefaults }) {
      const expandRes = await Promise.resolve(
        adapter.expandPrompt({
          rawInput: state.rawInput,
          domainId,
          clarificationQuestion: clarificationQuestion || null,
          clarificationAnswer: clarificationAnswer ?? null,
          mode: 'mock',
          maxInputChars: maxChars,
          schemaPack
        })
      );

      if (!expandRes || !expandRes.ok) {
        state.status = 'error';
        state.error = {
          errorCode: (expandRes && expandRes.errorCode) || 'INFERENCE_UNAVAILABLE',
          message: (expandRes && expandRes.message) || 'Prompt expansion failed.'
        };
        return { ok: false, ...state.error };
      }

      const domainCfg = schemaPack.domains[expandRes.domainId];
      state.domainId = expandRes.domainId;
      if (!state.domainDisplayName || state.domainId !== domainId) {
        state.domainDisplayName = domainCfg ? domainCfg.display_name : expandRes.domainId;
      }
      if (!state.domainShortLabel) {
        state.domainShortLabel = state.domainId === 'generic' ? 'Generic' : state.domainDisplayName;
      }
      state.backendUsed = expandRes.backendUsed || 'mock';
      state.lastLatencyMs = typeof expandRes.latencyMs === 'number' ? expandRes.latencyMs : null;
      state.usedDefaults = typeof expandRes.usedDefaults === 'boolean' ? expandRes.usedDefaults : Boolean(usedDefaults);
      state.clarificationError = '';
      state.generationCount += 1;

      if (validator && typeof validator.validateExpansion === 'function') {
        const check = validator.validateExpansion(expandRes.rawMarkdown, expandRes.domainId, schemaPack, { strict: true });
        state.schemaValid = Boolean(check.valid);
        state.validationWarning = check.valid ? '' : `Schema check warning: ${check.errors.join('; ')}`;
      } else {
        state.schemaValid = null;
        state.validationWarning = '';
      }

      state.sections = (expandRes.sections || []).map((sec) => ({
        id: sec.id,
        header: sec.header,
        originalContent: sec.content,
        content: sec.content,
        editDiff: { sectionId: sec.id, beforeLength: sec.content.length, afterLength: sec.content.length, editRatio: 0 }
      }));
      state.status = 'ready';
      return { ok: true, snapshot: getSnapshot() };
    }

    async function runFlow(isRegenerate) {
      const now = nowFn();
      if (state.inFlight) {
        return { ok: false, skipped: true, reason: 'IN_FLIGHT' };
      }
      if (debounceMs > 0 && lastTriggerAt > 0 && now - lastTriggerAt < debounceMs) {
        return { ok: false, skipped: true, reason: 'DEBOUNCED' };
      }

      const validation = validatePromptInput(state.rawInput, maxChars);
      if (!validation.valid) {
        state.status = 'error';
        state.error = { errorCode: validation.errorCode, message: validation.message };
        emitState();
        return { ok: false, errorCode: validation.errorCode, message: validation.message };
      }

      lastTriggerAt = now;
      state.inFlight = true;
      state.status = 'loading';
      state.error = null;
      state.clarificationError = '';
      state.validationWarning = '';
      if (isRegenerate) {
        state.sections = [];
        state.schemaValid = null;
      }
      emitState();

      try {
        const gateRes = await Promise.resolve(
          adapter.classifyAndScoreAmbiguity(state.rawInput, {
            maxInputChars: maxChars,
            schemaPack
          })
        );

        if (!gateRes || !gateRes.ok) {
          state.status = 'error';
          state.error = {
            errorCode: (gateRes && gateRes.errorCode) || 'INFERENCE_UNAVAILABLE',
            message: (gateRes && gateRes.message) || 'Domain classification failed.'
          };
          return { ok: false, ...state.error };
        }

        // Resolve domain via schemaSelector (ESK-013) or fall back to raw adapter result (ESK-012 standalone).
        let resolved;
        if (schemaSelector && typeof schemaSelector.select === 'function') {
          resolved = schemaSelector.select({
            domainScores: gateRes.domainScores,
            domainConfidence: gateRes.domainConfidence,
            predictedDomainId: gateRes.domainId,
            manualOverrideId: state.manualOverrideId
          });
          if (!resolved.ok) {
            state.status = 'error';
            state.error = { errorCode: resolved.errorCode, message: resolved.message };
            return { ok: false, ...state.error };
          }
        } else {
          const cfg = schemaPack.domains[gateRes.domainId];
          resolved = {
            ok: true,
            domainId: gateRes.domainId,
            displayName: cfg ? cfg.display_name : gateRes.domainId,
            shortLabel: gateRes.domainId === 'generic' ? 'Generic' : (cfg ? cfg.display_name : gateRes.domainId),
            domainConfidence: typeof gateRes.domainConfidence === 'number' ? gateRes.domainConfidence : null,
            usedFallback: gateRes.domainId === 'generic',
            isManualOverride: false
          };
        }

        applyResolvedDomain(resolved);

        // If ambiguityGate is wired (ESK-013), evaluate Ask-or-Expand before calling expandPrompt.
        if (ambiguityGate && typeof ambiguityGate.evaluateRequest === 'function') {
          const baseThreshold = (schemaSelector && typeof schemaSelector.getBaseAmbiguityThreshold === 'function')
            ? schemaSelector.getBaseAmbiguityThreshold(resolved.domainId)
            : (schemaPack.domains[resolved.domainId]?.ambiguity_threshold ?? schemaPack.global_defaults.ambiguity_threshold);

          const domainChangedByOverride = resolved.isManualOverride && resolved.domainId !== gateRes.domainId;
          const missingSlots = domainChangedByOverride ? [] : (gateRes.missingSlots || []);
          const clarifyingQuestion = domainChangedByOverride ? null : (gateRes.clarifyingQuestion || null);
          const fallbackQuestion = (schemaSelector && typeof schemaSelector.getFallbackQuestionForSlot === 'function')
            ? schemaSelector.getFallbackQuestionForSlot(
              resolved.domainId,
              missingSlots.length > 0 ? missingSlots[0].slotId : null
            )
            : null;

          const decision = ambiguityGate.evaluateRequest({
            domainId: resolved.domainId,
            ambiguityScore: gateRes.ambiguityScore,
            baseThreshold,
            personalizationOffset,
            missingSlots,
            clarifyingQuestion,
            fallbackQuestion,
            isRegenerate
          });

          syncGateSnapshot();

          if (decision.action === 'ask') {
            state.status = 'awaiting_clarification';
            return {
              ok: true,
              action: 'ask',
              snapshot: getSnapshot()
            };
          }

          const expanded = await executeExpand({
            domainId: resolved.domainId,
            clarificationQuestion: decision.clarificationQuestion,
            clarificationAnswer: decision.clarificationAnswer,
            usedDefaults: decision.usedDefaults
          });
          syncGateSnapshot();
          return expanded;
        }

        // Backward-compatible ESK-012 path (no ambiguityGate provided).
        return await executeExpand({
          domainId: resolved.domainId,
          clarificationQuestion: null,
          clarificationAnswer: null,
          usedDefaults: true
        });
      } catch (err) {
        state.status = 'error';
        state.error = {
          errorCode: 'INFERENCE_UNAVAILABLE',
          message: err && err.message ? err.message : 'Unexpected inference error.'
        };
        return { ok: false, ...state.error };
      } finally {
        state.inFlight = false;
        emitState();
      }
    }

    function submit() {
      return runFlow(false);
    }

    function regenerate() {
      return runFlow(true);
    }

    async function submitClarificationAnswer(answerText) {
      if (state.inFlight) {
        return { ok: false, skipped: true, reason: 'IN_FLIGHT' };
      }
      if (!ambiguityGate || typeof ambiguityGate.submitAnswer !== 'function') {
        return { ok: false, errorCode: 'NO_ACTIVE_QUESTION', message: 'Ambiguity gate is not configured.' };
      }

      const gateResult = ambiguityGate.submitAnswer(answerText);
      if (!gateResult.ok) {
        state.clarificationError = gateResult.message;
        syncGateSnapshot();
        emitState();
        return gateResult;
      }

      state.inFlight = true;
      state.status = 'loading';
      state.error = null;
      state.clarificationError = '';
      syncGateSnapshot();
      emitState();

      try {
        const res = await executeExpand({
          domainId: state.domainId || gateResult.domainId,
          clarificationQuestion: gateResult.clarificationQuestion,
          clarificationAnswer: gateResult.clarificationAnswer,
          usedDefaults: false
        });
        syncGateSnapshot();
        return res;
      } catch (err) {
        state.status = 'error';
        state.error = {
          errorCode: 'INFERENCE_UNAVAILABLE',
          message: err && err.message ? err.message : 'Unexpected inference error.'
        };
        return { ok: false, ...state.error };
      } finally {
        state.inFlight = false;
        emitState();
      }
    }

    async function skipClarification() {
      if (state.inFlight) {
        return { ok: false, skipped: true, reason: 'IN_FLIGHT' };
      }
      if (!ambiguityGate || typeof ambiguityGate.skipQuestion !== 'function') {
        return { ok: false, errorCode: 'NO_ACTIVE_QUESTION', message: 'Ambiguity gate is not configured.' };
      }

      const gateResult = ambiguityGate.skipQuestion();
      if (!gateResult.ok) {
        return gateResult;
      }

      state.inFlight = true;
      state.status = 'loading';
      state.error = null;
      state.clarificationError = '';
      syncGateSnapshot();
      emitState();

      try {
        const res = await executeExpand({
          domainId: state.domainId || gateResult.domainId,
          clarificationQuestion: gateResult.clarificationQuestion,
          clarificationAnswer: null,
          usedDefaults: true
        });
        syncGateSnapshot();
        return res;
      } catch (err) {
        state.status = 'error';
        state.error = {
          errorCode: 'INFERENCE_UNAVAILABLE',
          message: err && err.message ? err.message : 'Unexpected inference error.'
        };
        return { ok: false, ...state.error };
      } finally {
        state.inFlight = false;
        emitState();
      }
    }

    function dismissClarification() {
      if (!ambiguityGate || typeof ambiguityGate.dismissQuestion !== 'function') {
        return { ok: false, errorCode: 'NO_ACTIVE_QUESTION', message: 'Ambiguity gate is not configured.' };
      }
      const res = ambiguityGate.dismissQuestion();
      if (res.ok) {
        state.clarificationError = '';
        state.status = state.sections.length > 0 ? 'ready' : 'idle';
        syncGateSnapshot();
        emitState();
      }
      return res;
    }

    async function setDomainOverride(domainIdOrAuto) {
      if (!schemaSelector || typeof schemaSelector.setManualOverride !== 'function') {
        return { ok: false, errorCode: 'SELECTOR_UNAVAILABLE', message: 'Schema selector is not configured.' };
      }
      const next = (!domainIdOrAuto || domainIdOrAuto === 'auto') ? null : domainIdOrAuto;
      const res = schemaSelector.setManualOverride(next);
      if (!res.ok) {
        return res;
      }
      state.manualOverrideId = res.manualOverrideId;
      state.domainIsManualOverride = Boolean(res.manualOverrideId);

      // Reset debounce so immediate domain override takes effect cleanly.
      lastTriggerAt = 0;

      if (state.status === 'awaiting_clarification') {
        clearGateState();
        state.status = 'idle';
        emitState();
        return { ok: true, manualOverrideId: state.manualOverrideId, gateReset: true };
      }

      if (state.sections.length > 0 && validatePromptInput(state.rawInput, maxChars).valid) {
        return runFlow(true);
      }

      emitState();
      return { ok: true, manualOverrideId: state.manualOverrideId };
    }

    function updateSection(sectionId, nextContent) {
      const target = state.sections.find((s) => s.id === sectionId);
      if (!target) return null;

      target.content = typeof nextContent === 'string' ? nextContent : '';
      const diff = computeSectionEditDiff(sectionId, target.originalContent, target.content);
      target.editDiff = diff;
      onSectionEdit(diff);
      emitState();
      return diff;
    }

    function getAssembledMarkdown() {
      if (!state.domainId || state.sections.length === 0) return '';
      const map = new Map(state.sections.map((s) => [s.id, s.content]));
      return formatSectionsToMarkdown(state.domainId, map, schemaPack);
    }

    async function copyMarkdown(clipboardImpl) {
      const markdown = getAssembledMarkdown();
      if (!markdown) {
        return { ok: false, method: null, message: 'Nothing to copy yet.' };
      }

      if (clipboardImpl && typeof clipboardImpl.writeText === 'function') {
        try {
          await clipboardImpl.writeText(markdown);
          return { ok: true, method: 'clipboard-api', markdown };
        } catch (_) {
          // Fall through to legacy fallback when Clipboard API is denied or unavailable.
        }
      }

      if (clipboardImpl && typeof clipboardImpl.fallbackCopy === 'function') {
        try {
          const copied = await clipboardImpl.fallbackCopy(markdown);
          if (copied) {
            return { ok: true, method: 'exec-command-fallback', markdown };
          }
        } catch (_) {
          // Handled below.
        }
      }

      return { ok: false, method: null, message: 'Unable to copy to clipboard.' };
    }

    return {
      getSnapshot,
      setRawInput,
      submit,
      regenerate,
      submitClarificationAnswer,
      skipClarification,
      dismissClarification,
      setDomainOverride,
      updateSection,
      getAssembledMarkdown,
      copyMarkdown
    };
  }

  return {
    DEFAULT_MAX_INPUT_CHARS,
    DEFAULT_DEBOUNCE_MS,
    getMaxInputChars,
    validatePromptInput,
    applyPasteWithLimit,
    computeSectionEditDiff,
    formatSectionsToMarkdown,
    buildExportFilename,
    createPanelController
  };
});
