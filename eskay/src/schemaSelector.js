// schemaSelector.js - Versioned domain schema selector & manual override manager (ESK-013).
// Dynamically reads schemas, thresholds, and fallback rules from schemas.v1.json (FR-SCH-1..3, FR-AMB-5).
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(require('../schemas/schema_validator'));
  } else {
    root.EskaySchemaSelector = factory(root.EskaySchemaValidator || null);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (defaultValidator) {
  'use strict';

  const SHORT_LABELS = {
    creative_concept: 'Creative Concept',
    software_requirements: 'Software Requirements',
    marketing_content: 'Marketing Content',
    research_framing: 'Research Framing',
    generic: 'Generic'
  };

  function getFallbackDomainId(schemaPack) {
    return (schemaPack && schemaPack.global_defaults && schemaPack.global_defaults.fallback_domain_id) || 'generic';
  }

  function getDomainConfig(domainId, schemaPack) {
    if (!schemaPack || !schemaPack.domains || !domainId) return null;
    const cfg = schemaPack.domains[domainId];
    return cfg && cfg.enabled ? cfg : null;
  }

  function getShortLabel(domainId, domainCfg) {
    if (SHORT_LABELS[domainId]) return SHORT_LABELS[domainId];
    if (domainCfg && domainCfg.is_fallback) return 'Generic';
    return (domainCfg && domainCfg.display_name) || domainId;
  }

  function getEnabledDomains(schemaPack) {
    if (!schemaPack || !schemaPack.domains) return [];
    const fallbackId = getFallbackDomainId(schemaPack);
    const entries = Object.entries(schemaPack.domains)
      .filter(([, cfg]) => Boolean(cfg && cfg.enabled))
      .map(([id, cfg]) => ({
        id,
        displayName: cfg.display_name || id,
        shortLabel: getShortLabel(id, cfg),
        isFallback: Boolean(cfg.is_fallback || id === fallbackId),
        domainConfidenceThreshold: getDomainConfidenceThreshold(id, schemaPack),
        ambiguityThreshold: getBaseAmbiguityThreshold(id, schemaPack),
        sections: cfg.sections || [],
        highImpactSlots: cfg.high_impact_slots || []
      }));

    // Keep fallback ("Generic") last in dropdown lists.
    entries.sort((a, b) => Number(a.isFallback) - Number(b.isFallback));
    return entries;
  }

  function getDomainConfidenceThreshold(domainId, schemaPack) {
    const globalsCfg = (schemaPack && schemaPack.global_defaults) || {};
    const cfg = schemaPack && schemaPack.domains && schemaPack.domains[domainId];
    if (cfg && typeof cfg.domain_confidence_threshold === 'number') {
      return cfg.domain_confidence_threshold;
    }
    return typeof globalsCfg.domain_confidence_threshold === 'number'
      ? globalsCfg.domain_confidence_threshold
      : 0.55;
  }

  function getBaseAmbiguityThreshold(domainId, schemaPack) {
    const globalsCfg = (schemaPack && schemaPack.global_defaults) || {};
    const cfg = schemaPack && schemaPack.domains && schemaPack.domains[domainId];
    if (cfg && typeof cfg.ambiguity_threshold === 'number') {
      return cfg.ambiguity_threshold;
    }
    return typeof globalsCfg.ambiguity_threshold === 'number'
      ? globalsCfg.ambiguity_threshold
      : 0.65;
  }

  function getFallbackQuestionForSlot(domainId, slotId, schemaPack) {
    const cfg = getDomainConfig(domainId, schemaPack) || getDomainConfig(getFallbackDomainId(schemaPack), schemaPack);
    const slots = (cfg && cfg.high_impact_slots) || [];
    if (slotId) {
      const exact = slots.find((s) => s.slot_id === slotId);
      if (exact && exact.fallback_question) return exact.fallback_question;
    }
    if (slots.length > 0 && slots[0].fallback_question) {
      return slots[0].fallback_question;
    }
    return 'Could you clarify the main requirement or target constraint for this prompt?';
  }

  function fallbackSelectFromScores(scores, schemaPack) {
    const fallbackId = getFallbackDomainId(schemaPack);
    const domains = (schemaPack && schemaPack.domains) || {};
    const tieEps = (schemaPack.global_defaults && typeof schemaPack.global_defaults.multi_domain_tie_epsilon === 'number')
      ? schemaPack.global_defaults.multi_domain_tie_epsilon
      : 0.03;
    const tieOrder = (schemaPack.global_defaults && Array.isArray(schemaPack.global_defaults.multi_domain_tie_break_order))
      ? schemaPack.global_defaults.multi_domain_tie_break_order
      : [];

    const candidates = [];
    for (const [domId, score] of Object.entries(scores || {})) {
      const cfg = domains[domId];
      if (!cfg || !cfg.enabled || cfg.is_fallback) continue;
      const threshold = getDomainConfidenceThreshold(domId, schemaPack);
      if (typeof score === 'number' && score >= threshold) {
        candidates.push([domId, score]);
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

  function resolveDomainSelection(input) {
    const {
      domainScores = null,
      domainConfidence = null,
      predictedDomainId = null,
      manualOverrideId = null,
      schemaPack,
      validator = defaultValidator
    } = input || {};

    if (!schemaPack || !schemaPack.domains) {
      throw new Error('resolveDomainSelection requires an explicit schemaPack object.');
    }

    const fallbackId = getFallbackDomainId(schemaPack);

    if (manualOverrideId) {
      const overrideCfg = getDomainConfig(manualOverrideId, schemaPack);
      if (!overrideCfg) {
        return {
          ok: false,
          errorCode: 'UNKNOWN_OR_DISABLED_DOMAIN',
          message: `Domain "${manualOverrideId}" is unknown or disabled in schemaPack.`
        };
      }
      return {
        ok: true,
        domainId: manualOverrideId,
        displayName: overrideCfg.display_name || manualOverrideId,
        shortLabel: getShortLabel(manualOverrideId, overrideCfg),
        domainConfidence: typeof domainConfidence === 'number' ? domainConfidence : null,
        thresholdUsed: getDomainConfidenceThreshold(manualOverrideId, schemaPack),
        usedFallback: false,
        isManualOverride: true,
        reason: 'manual_override'
      };
    }

    let selectedId = fallbackId;
    let selectedConfidence = typeof domainConfidence === 'number' ? domainConfidence : null;
    let usedFallback = false;
    let reason = 'auto_detected';

    if (domainScores && typeof domainScores === 'object' && Object.keys(domainScores).length > 0) {
      selectedId = (validator && typeof validator.selectDomainWithFallback === 'function')
        ? validator.selectDomainWithFallback(domainScores, schemaPack)
        : fallbackSelectFromScores(domainScores, schemaPack);

      if (selectedId === fallbackId) {
        usedFallback = true;
        reason = 'below_domain_threshold';
      } else if (typeof domainScores[selectedId] === 'number') {
        selectedConfidence = domainScores[selectedId];
      }
    } else if (predictedDomainId) {
      const predCfg = getDomainConfig(predictedDomainId, schemaPack);
      if (!predCfg || predCfg.is_fallback || predictedDomainId === fallbackId) {
        selectedId = fallbackId;
        usedFallback = true;
        reason = 'predicted_fallback';
      } else {
        const threshold = getDomainConfidenceThreshold(predictedDomainId, schemaPack);
        if (typeof domainConfidence === 'number' && domainConfidence < threshold) {
          selectedId = fallbackId;
          usedFallback = true;
          reason = 'below_domain_threshold';
        } else {
          selectedId = predictedDomainId;
        }
      }
    } else {
      selectedId = fallbackId;
      usedFallback = true;
      reason = 'no_domain_signal';
    }

    const finalCfg = getDomainConfig(selectedId, schemaPack) || schemaPack.domains[fallbackId];
    return {
      ok: true,
      domainId: selectedId,
      displayName: (finalCfg && finalCfg.display_name) || selectedId,
      shortLabel: getShortLabel(selectedId, finalCfg),
      domainConfidence: selectedConfidence,
      thresholdUsed: getDomainConfidenceThreshold(selectedId, schemaPack),
      usedFallback,
      isManualOverride: false,
      reason
    };
  }

  function createSchemaSelector(config) {
    const { schemaPack, validator = defaultValidator } = config || {};
    if (!schemaPack || !schemaPack.domains) {
      throw new Error('createSchemaSelector requires an explicit schemaPack object.');
    }

    let manualOverrideId = null;

    return {
      getSchemaPack: () => schemaPack,
      getFallbackDomainId: () => getFallbackDomainId(schemaPack),
      getEnabledDomains: () => getEnabledDomains(schemaPack),
      getDomainConfig: (domainId) => getDomainConfig(domainId, schemaPack),
      getBaseAmbiguityThreshold: (domainId) => getBaseAmbiguityThreshold(domainId, schemaPack),
      getDomainConfidenceThreshold: (domainId) => getDomainConfidenceThreshold(domainId, schemaPack),
      getFallbackQuestionForSlot: (domainId, slotId) => getFallbackQuestionForSlot(domainId, slotId, schemaPack),
      getManualOverride: () => manualOverrideId,
      setManualOverride(domainId) {
        if (!domainId || domainId === 'auto') {
          manualOverrideId = null;
          return { ok: true, manualOverrideId: null };
        }
        const cfg = getDomainConfig(domainId, schemaPack);
        if (!cfg) {
          return {
            ok: false,
            errorCode: 'UNKNOWN_OR_DISABLED_DOMAIN',
            message: `Domain "${domainId}" is unknown or disabled in schemaPack.`
          };
        }
        manualOverrideId = domainId;
        return { ok: true, manualOverrideId };
      },
      clearManualOverride() {
        manualOverrideId = null;
      },
      select(params) {
        return resolveDomainSelection({
          ...(params || {}),
          manualOverrideId: (params && params.manualOverrideId !== undefined)
            ? params.manualOverrideId
            : manualOverrideId,
          schemaPack,
          validator
        });
      }
    };
  }

  return {
    getFallbackDomainId,
    getDomainConfig,
    getEnabledDomains,
    getDomainConfidenceThreshold,
    getBaseAmbiguityThreshold,
    getFallbackQuestionForSlot,
    resolveDomainSelection,
    createSchemaSelector
  };
});
