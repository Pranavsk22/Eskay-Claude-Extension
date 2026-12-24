// ambiguityGate.js - Ask-or-Expand Ambiguity Gate state machine & telemetry emitter (ESK-013).
// Enforces versioned threshold comparisons (< asks, >= expands) and strict max-1-question invariant (NFR-USE-1).
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.EskayAmbiguityGate = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const MIN_EFFECTIVE_THRESHOLD = 0.25;
  const MAX_EFFECTIVE_THRESHOLD = 0.90;
  const MAX_QUESTIONS_PER_REQUEST = 1;

  function clamp(val, min, max) {
    return Math.min(max, Math.max(min, val));
  }

  function computeEffectiveThreshold(baseThreshold, personalizationOffset = 0) {
    const base = typeof baseThreshold === 'number' && !Number.isNaN(baseThreshold) ? baseThreshold : 0.65;
    const offset = typeof personalizationOffset === 'number' && !Number.isNaN(personalizationOffset)
      ? personalizationOffset
      : 0;
    return Number(clamp(base + offset, MIN_EFFECTIVE_THRESHOLD, MAX_EFFECTIVE_THRESHOLD).toFixed(4));
  }

  function normalizeSingleQuestion(question) {
    if (typeof question !== 'string') return null;
    const trimmed = question.trim().replace(/\s+/g, ' ');
    if (!trimmed) return null;
    const firstQIdx = trimmed.indexOf('?');
    if (firstQIdx === -1) {
      return `${trimmed.replace(/[.!;:]+$/, '')}?`;
    }
    return trimmed.slice(0, firstQIdx + 1);
  }

  function evaluateAmbiguity(params) {
    const {
      ambiguityScore,
      baseThreshold = 0.65,
      personalizationOffset = 0,
      missingSlots = [],
      clarifyingQuestion = null
    } = params || {};

    const score = typeof ambiguityScore === 'number' && !Number.isNaN(ambiguityScore)
      ? clamp(ambiguityScore, 0, 1)
      : 0;
    const effectiveThreshold = computeEffectiveThreshold(baseThreshold, personalizationOffset);

    // Deterministic boundary rule (TC-013-1):
    // score < effectiveThreshold -> ASK; score >= effectiveThreshold -> EXPAND.
    const isAmbiguous = score < effectiveThreshold;
    const normalizedQuestion = isAmbiguous ? normalizeSingleQuestion(clarifyingQuestion) : null;

    return {
      isAmbiguous,
      ambiguityScore: Number(score.toFixed(4)),
      effectiveThreshold,
      missingSlots: Array.isArray(missingSlots) ? missingSlots : [],
      clarifyingQuestion: normalizedQuestion
    };
  }

  function createAmbiguityGate(config) {
    const {
      onEvent = () => {},
      nowFn = () => Date.now()
    } = config || {};

    const state = {
      status: 'idle', // idle | awaiting_clarification | resolved_answered | resolved_skipped | resolved_clear | dismissed
      domainId: null,
      questionTurnsUsed: 0,
      pendingQuestion: null,
      pendingMissingSlots: [],
      clarificationQuestion: null,
      clarificationAnswer: null,
      usedDefaults: true,
      ambiguityScore: null,
      effectiveThreshold: null
    };

    const eventLog = [];

    function emit(type, extra) {
      const event = {
        type,
        domainId: state.domainId,
        slotId: state.pendingMissingSlots.length > 0 ? state.pendingMissingSlots[0].slotId : null,
        ambiguityScore: state.ambiguityScore,
        effectiveThreshold: state.effectiveThreshold,
        timestamp: nowFn(),
        ...(extra || {})
      };
      eventLog.push(event);
      onEvent(event);
      return event;
    }

    function getState() {
      return {
        ...state,
        pendingMissingSlots: state.pendingMissingSlots.map((s) => ({ ...s }))
      };
    }

    function getEvents() {
      return eventLog.map((e) => ({ ...e }));
    }

    function reset() {
      state.status = 'idle';
      state.domainId = null;
      state.questionTurnsUsed = 0;
      state.pendingQuestion = null;
      state.pendingMissingSlots = [];
      state.clarificationQuestion = null;
      state.clarificationAnswer = null;
      state.usedDefaults = true;
      state.ambiguityScore = null;
      state.effectiveThreshold = null;
    }

    function evaluateRequest(params) {
      const {
        domainId = 'generic',
        ambiguityScore,
        baseThreshold = 0.65,
        personalizationOffset = 0,
        missingSlots = [],
        clarifyingQuestion = null,
        fallbackQuestion = null,
        isRegenerate = false
      } = params || {};

      // NFR-USE-1: Never enter a second clarification turn for the same request or on Regenerate.
      if (isRegenerate || state.questionTurnsUsed >= MAX_QUESTIONS_PER_REQUEST) {
        return {
          action: 'expand',
          reason: isRegenerate ? 'regenerate_preserves_clarification' : 'max_one_question_enforced',
          domainId: state.domainId || domainId,
          clarificationQuestion: state.clarificationQuestion,
          clarificationAnswer: state.clarificationAnswer,
          usedDefaults: state.clarificationAnswer === null,
          ambiguityScore: state.ambiguityScore,
          effectiveThreshold: state.effectiveThreshold
        };
      }

      const evaluation = evaluateAmbiguity({
        ambiguityScore,
        baseThreshold,
        personalizationOffset,
        missingSlots,
        clarifyingQuestion: clarifyingQuestion || fallbackQuestion
      });

      state.domainId = domainId;
      state.ambiguityScore = evaluation.ambiguityScore;
      state.effectiveThreshold = evaluation.effectiveThreshold;
      state.pendingMissingSlots = evaluation.missingSlots;

      if (evaluation.isAmbiguous && evaluation.clarifyingQuestion) {
        state.status = 'awaiting_clarification';
        state.questionTurnsUsed = 1;
        state.pendingQuestion = evaluation.clarifyingQuestion;
        state.clarificationQuestion = evaluation.clarifyingQuestion;
        state.clarificationAnswer = null;
        state.usedDefaults = false;

        emit('asked', { clarifyingQuestion: state.pendingQuestion });

        return {
          action: 'ask',
          reason: 'below_ambiguity_threshold',
          domainId,
          clarifyingQuestion: state.pendingQuestion,
          missingSlots: state.pendingMissingSlots.map((s) => ({ ...s })),
          ambiguityScore: state.ambiguityScore,
          effectiveThreshold: state.effectiveThreshold
        };
      }

      state.status = 'resolved_clear';
      state.pendingQuestion = null;
      state.clarificationQuestion = null;
      state.clarificationAnswer = null;
      state.usedDefaults = true;

      emit('bypassed_clear');

      return {
        action: 'expand',
        reason: evaluation.isAmbiguous ? 'no_question_available' : 'above_or_equal_threshold',
        domainId,
        clarificationQuestion: null,
        clarificationAnswer: null,
        usedDefaults: true,
        ambiguityScore: state.ambiguityScore,
        effectiveThreshold: state.effectiveThreshold
      };
    }

    function submitAnswer(answerText) {
      if (state.status !== 'awaiting_clarification') {
        return {
          ok: false,
          errorCode: 'NO_ACTIVE_QUESTION',
          message: 'There is no active clarifying question to answer.'
        };
      }

      const cleanAnswer = typeof answerText === 'string' ? answerText.trim() : '';
      if (!cleanAnswer) {
        return {
          ok: false,
          errorCode: 'EMPTY_ANSWER',
          message: 'Enter a brief answer or click Skip (Use Defaults).'
        };
      }

      state.status = 'resolved_answered';
      state.clarificationAnswer = cleanAnswer;
      state.pendingQuestion = null;
      state.usedDefaults = false;

      emit('answered', { answerLength: cleanAnswer.length });

      return {
        ok: true,
        action: 'expand',
        domainId: state.domainId,
        clarificationQuestion: state.clarificationQuestion,
        clarificationAnswer: cleanAnswer,
        usedDefaults: false
      };
    }

    function skipQuestion() {
      if (state.status !== 'awaiting_clarification') {
        return {
          ok: false,
          errorCode: 'NO_ACTIVE_QUESTION',
          message: 'There is no active clarifying question to skip.'
        };
      }

      state.status = 'resolved_skipped';
      state.clarificationAnswer = null;
      state.pendingQuestion = null;
      state.usedDefaults = true;

      // FR-AMB-4: emit skip signal for downstream personalization (ESK-016).
      emit('skipped', { signal: 'question_skipped' });

      return {
        ok: true,
        action: 'expand',
        domainId: state.domainId,
        clarificationQuestion: state.clarificationQuestion,
        clarificationAnswer: null,
        usedDefaults: true
      };
    }

    function dismissQuestion() {
      if (state.status !== 'awaiting_clarification') {
        return {
          ok: false,
          errorCode: 'NO_ACTIVE_QUESTION',
          message: 'There is no active clarifying question to dismiss.'
        };
      }

      const dismissedSlotId = state.pendingMissingSlots.length > 0 ? state.pendingMissingSlots[0].slotId : null;
      const dismissedDomain = state.domainId;

      state.status = 'dismissed';
      state.pendingQuestion = null;
      state.pendingMissingSlots = [];
      state.clarificationQuestion = null;
      state.clarificationAnswer = null;
      state.usedDefaults = true;

      emit('dismissed', { domainId: dismissedDomain, slotId: dismissedSlotId });

      return {
        ok: true,
        action: 'cancel'
      };
    }

    return {
      getState,
      getEvents,
      reset,
      evaluateRequest,
      submitAnswer,
      skipQuestion,
      dismissQuestion
    };
  }

  return {
    MIN_EFFECTIVE_THRESHOLD,
    MAX_EFFECTIVE_THRESHOLD,
    MAX_QUESTIONS_PER_REQUEST,
    clamp,
    computeEffectiveThreshold,
    normalizeSingleQuestion,
    evaluateAmbiguity,
    createAmbiguityGate
  };
});
