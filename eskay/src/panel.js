// panel.js - Browser DOM bindings for Eskay v3 Side Panel (ESK-012 + ESK-013).
// Connects strictly to local schemas/schemas.v1.json and mockInferenceAdapter.js (no ONNX, no network).
(() => {
  'use strict';

  const DRAFT_STORAGE_KEY = 'eskay_draft_v1';

  const els = {
    settingsToggle: document.getElementById('ek-settings-toggle'),
    settingsDrawer: document.getElementById('ek-settings-drawer'),
    globalError: document.getElementById('ek-global-error'),
    draftBanner: document.getElementById('ek-draft-banner'),
    restoreDraftBtn: document.getElementById('ek-restore-draft-btn'),
    discardDraftBtn: document.getElementById('ek-discard-draft-btn'),
    promptInput: document.getElementById('ek-prompt-input'),
    charCounter: document.getElementById('ek-char-counter'),
    saveDraftBtn: document.getElementById('ek-save-draft-btn'),
    inputNotice: document.getElementById('ek-input-notice'),
    expandBtn: document.getElementById('ek-expand-btn'),
    loadingSection: document.getElementById('ek-loading-section'),
    clarifySection: document.getElementById('ek-clarify-section'),
    clarifyDomainPill: document.getElementById('ek-clarify-domain-pill'),
    clarifySlotHint: document.getElementById('ek-clarify-slot-hint'),
    clarifyQuestion: document.getElementById('ek-clarify-question'),
    clarifyAnswer: document.getElementById('ek-clarify-answer'),
    clarifyError: document.getElementById('ek-clarify-error'),
    clarifySubmitBtn: document.getElementById('ek-clarify-submit-btn'),
    clarifySkipBtn: document.getElementById('ek-clarify-skip-btn'),
    clarifyDismissBtn: document.getElementById('ek-clarify-dismiss-btn'),
    outputSection: document.getElementById('ek-output-section'),
    domainPill: document.getElementById('ek-domain-pill'),
    domainModeChip: document.getElementById('ek-domain-mode-chip'),
    domainOverride: document.getElementById('ek-domain-override'),
    backendPill: document.getElementById('ek-backend-pill'),
    regenerateBtn: document.getElementById('ek-regenerate-btn'),
    copyBtn: document.getElementById('ek-copy-btn'),
    exportBtn: document.getElementById('ek-export-btn'),
    schemaWarning: document.getElementById('ek-schema-warning'),
    sectionsContainer: document.getElementById('ek-sections-container'),
    versionMeta: document.getElementById('ek-version-meta'),
    toast: document.getElementById('ek-toast')
  };

  let controller = null;
  let schemaPack = null;
  let schemaSelector = null;
  let ambiguityGate = null;
  let renderedGeneration = -1;
  let lastClarifyQuestion = null;
  let toastTimer = null;
  let pasteWarningActive = false;

  function showToast(message, isError = false) {
    if (!els.toast) return;
    els.toast.textContent = message;
    els.toast.classList.toggle('is-error', Boolean(isError));
    els.toast.hidden = false;
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      els.toast.hidden = true;
    }, 2600);
  }

  function renderVersionMetadata(pack) {
    if (!els.versionMeta) return;
    const parts = [];
    if (typeof chrome !== 'undefined' && chrome.runtime && typeof chrome.runtime.getManifest === 'function') {
      const manifest = chrome.runtime.getManifest();
      if (manifest && manifest.version) {
        parts.push(`Eskay v${manifest.version}`);
      }
    }
    if (pack && pack.schema_pack_version) {
      parts.push(`Schema v${pack.schema_pack_version}`);
    }
    els.versionMeta.textContent = parts.join(' \u00B7 ');
    els.versionMeta.hidden = parts.length === 0;
  }

  function showGlobalError(message) {
    if (!els.globalError) return;
    els.globalError.textContent = message;
    els.globalError.hidden = !message;
  }

  function setInputNotice(message, level = 'warning') {
    if (!els.inputNotice) return;
    if (!message) {
      els.inputNotice.textContent = '';
      els.inputNotice.hidden = true;
      return;
    }
    els.inputNotice.textContent = message;
    els.inputNotice.classList.toggle('ek-notice-warning', level === 'warning');
    els.inputNotice.classList.toggle('ek-notice-error', level === 'error');
    els.inputNotice.hidden = false;
  }

  function autoResizeTextarea(textarea) {
    textarea.style.height = 'auto';
    textarea.style.height = `${Math.max(64, textarea.scrollHeight)}px`;
  }

  function getLocalStorageArea() {
    if (typeof chrome !== 'undefined' && chrome.storage && chrome.storage.local) {
      return chrome.storage.local;
    }
    return null;
  }

  function checkForSavedDraft() {
    const storage = getLocalStorageArea();
    if (!storage) return;
    try {
      storage.get([DRAFT_STORAGE_KEY], (result) => {
        if (chrome.runtime && chrome.runtime.lastError) return;
        const saved = result && result[DRAFT_STORAGE_KEY];
        // FR-INP-3: never auto-populate raw input on load; only surface explicit restore banner.
        if (typeof saved === 'string' && saved.trim().length > 0 && els.draftBanner) {
          els.draftBanner.hidden = false;
        }
      });
    } catch (_) {
      // Ignore storage access errors cleanly.
    }
  }

  function fallbackExecCommandCopy(text) {
    try {
      const helper = document.createElement('textarea');
      helper.value = text;
      helper.setAttribute('readonly', '');
      helper.style.position = 'fixed';
      helper.style.top = '-9999px';
      helper.style.left = '-9999px';
      document.body.appendChild(helper);
      helper.focus();
      helper.select();
      const copied = typeof document.execCommand === 'function' ? document.execCommand('copy') : false;
      document.body.removeChild(helper);
      return Boolean(copied);
    } catch (_) {
      return false;
    }
  }

  function populateDomainOverrideOptions() {
    if (!els.domainOverride || !schemaSelector) return;
    els.domainOverride.textContent = '';

    const autoOpt = document.createElement('option');
    autoOpt.value = 'auto';
    autoOpt.textContent = 'Auto-detect';
    els.domainOverride.appendChild(autoOpt);

    for (const dom of schemaSelector.getEnabledDomains()) {
      const opt = document.createElement('option');
      opt.value = dom.id;
      opt.textContent = dom.shortLabel;
      els.domainOverride.appendChild(opt);
    }
  }

  function formatDomainBadgeText(snapshot) {
    const label = snapshot.domainShortLabel || snapshot.domainDisplayName || snapshot.domainId || '';
    if (snapshot.domainUsedFallback || snapshot.domainIsManualOverride || typeof snapshot.domainConfidence !== 'number') {
      return label;
    }
    return `${label} (${Math.round(snapshot.domainConfidence * 100)}%)`;
  }

  function renderSections(snapshot) {
    if (!els.sectionsContainer) return;
    els.sectionsContainer.textContent = '';

    for (const sec of snapshot.sections) {
      const card = document.createElement('details');
      card.className = 'ek-section-card';
      card.open = true;
      card.dataset.sectionId = sec.id;

      const summary = document.createElement('summary');
      const titleSpan = document.createElement('span');
      titleSpan.className = 'ek-section-title';
      titleSpan.textContent = sec.header;

      const editedBadge = document.createElement('span');
      editedBadge.className = 'ek-section-edited-badge';
      editedBadge.dataset.editedBadge = sec.id;
      editedBadge.textContent = 'Edited';
      editedBadge.hidden = !(sec.editDiff && sec.editDiff.editRatio > 0);

      summary.appendChild(titleSpan);
      summary.appendChild(editedBadge);

      const body = document.createElement('div');
      body.className = 'ek-section-body';

      const editor = document.createElement('textarea');
      editor.className = 'ek-section-editor';
      editor.value = sec.content;
      editor.setAttribute('aria-label', `${sec.header} section content`);
      editor.dataset.sectionEditor = sec.id;

      editor.addEventListener('input', () => {
        autoResizeTextarea(editor);
        const diff = controller.updateSection(sec.id, editor.value);
        if (diff) {
          editedBadge.hidden = diff.editRatio === 0;
        }
      });

      body.appendChild(editor);
      card.appendChild(summary);
      card.appendChild(body);
      els.sectionsContainer.appendChild(card);

      autoResizeTextarea(editor);
    }

    renderedGeneration = snapshot.generationCount;
  }

  function renderComposerState(snapshot) {
    const core = window.EskayPanelCore;
    const validation = core.validatePromptInput(snapshot.rawInput, snapshot.maxChars);
    const len = validation.length;

    els.charCounter.textContent = `${len.toLocaleString()} / ${snapshot.maxChars.toLocaleString()}`;
    els.charCounter.classList.toggle('is-over', len > snapshot.maxChars);
    els.charCounter.classList.toggle('is-near', len <= snapshot.maxChars && len >= Math.floor(snapshot.maxChars * 0.9));

    const isOver = len > snapshot.maxChars;
    els.promptInput.setAttribute('aria-invalid', String(isOver));
    els.expandBtn.disabled = snapshot.inFlight || !validation.valid;
    els.saveDraftBtn.disabled = snapshot.inFlight || !validation.valid || !getLocalStorageArea();

    if (isOver) {
      pasteWarningActive = false;
      setInputNotice(validation.message, 'error');
    } else if (!pasteWarningActive) {
      if (snapshot.error && snapshot.error.errorCode === 'EMPTY_INPUT') {
        setInputNotice(snapshot.error.message, 'error');
      } else {
        setInputNotice('');
      }
    }
  }

  function renderClarifyCard(snapshot) {
    const showClarify = snapshot.status === 'awaiting_clarification' && Boolean(snapshot.pendingQuestion);
    els.clarifySection.hidden = !showClarify;

    if (!showClarify) {
      lastClarifyQuestion = null;
      els.clarifyError.textContent = '';
      els.clarifyError.hidden = true;
      return;
    }

    els.clarifyDomainPill.textContent = formatDomainBadgeText(snapshot);
    els.clarifyDomainPill.classList.toggle('is-fallback', Boolean(snapshot.domainUsedFallback));

    if (snapshot.pendingMissingSlots && snapshot.pendingMissingSlots.length > 0) {
      const slotLabels = snapshot.pendingMissingSlots.map((s) => s.label).join(', ');
      els.clarifySlotHint.textContent = `Missing details: ${slotLabels}`;
      els.clarifySlotHint.hidden = false;
    } else {
      els.clarifySlotHint.textContent = '';
      els.clarifySlotHint.hidden = true;
    }

    els.clarifyQuestion.textContent = snapshot.pendingQuestion;

    if (snapshot.pendingQuestion !== lastClarifyQuestion) {
      lastClarifyQuestion = snapshot.pendingQuestion;
      els.clarifyAnswer.value = '';
    }

    if (snapshot.clarificationError) {
      els.clarifyError.textContent = snapshot.clarificationError;
      els.clarifyError.hidden = false;
    } else {
      els.clarifyError.textContent = '';
      els.clarifyError.hidden = true;
    }

    els.clarifySubmitBtn.disabled = snapshot.inFlight;
    els.clarifySkipBtn.disabled = snapshot.inFlight;
    els.clarifyDismissBtn.disabled = snapshot.inFlight;
  }

  function render(snapshot) {
    renderComposerState(snapshot);

    els.loadingSection.hidden = snapshot.status !== 'loading';

    if (snapshot.error && snapshot.error.errorCode !== 'EMPTY_INPUT' && snapshot.error.errorCode !== 'INPUT_TOO_LONG') {
      showGlobalError(snapshot.error.message);
    } else {
      showGlobalError('');
    }

    renderClarifyCard(snapshot);

    const hasOutput = snapshot.sections.length > 0 && snapshot.status !== 'loading' && snapshot.status !== 'awaiting_clarification';
    els.outputSection.hidden = !hasOutput;

    if (hasOutput) {
      els.domainPill.textContent = formatDomainBadgeText(snapshot);
      els.domainPill.classList.toggle('is-fallback', Boolean(snapshot.domainUsedFallback));

      if (snapshot.domainIsManualOverride) {
        els.domainModeChip.textContent = 'Override';
        els.domainModeChip.hidden = false;
      } else if (snapshot.domainUsedFallback) {
        els.domainModeChip.textContent = 'Fallback';
        els.domainModeChip.hidden = false;
      } else {
        els.domainModeChip.textContent = '';
        els.domainModeChip.hidden = true;
      }

      if (els.domainOverride) {
        els.domainOverride.value = snapshot.manualOverrideId || 'auto';
        els.domainOverride.disabled = snapshot.inFlight;
      }

      els.backendPill.textContent = snapshot.backendUsed === 'mock' ? 'Mock' : snapshot.backendUsed;

      els.regenerateBtn.disabled = snapshot.inFlight || !window.EskayPanelCore.validatePromptInput(snapshot.rawInput, snapshot.maxChars).valid;
      els.copyBtn.disabled = snapshot.inFlight;
      els.exportBtn.disabled = snapshot.inFlight;

      if (snapshot.validationWarning) {
        els.schemaWarning.textContent = snapshot.validationWarning;
        els.schemaWarning.hidden = false;
      } else {
        els.schemaWarning.hidden = true;
      }

      if (snapshot.generationCount !== renderedGeneration) {
        renderSections(snapshot);
      }
    } else if (snapshot.sections.length === 0 && renderedGeneration !== -1) {
      els.sectionsContainer.textContent = '';
      renderedGeneration = -1;
    }
  }

  async function loadLocalSchemaPack() {
    const url = (typeof chrome !== 'undefined' && chrome.runtime && typeof chrome.runtime.getURL === 'function')
      ? chrome.runtime.getURL('schemas/schemas.v1.json')
      : 'schemas/schemas.v1.json';
    const response = await fetch(url);
    if (!response.ok) {
      throw new Error(`Failed to load local schema pack (HTTP ${response.status}).`);
    }
    return response.json();
  }

  function bindEvents() {
    els.settingsToggle.addEventListener('click', () => {
      const nextOpen = els.settingsDrawer.hidden;
      els.settingsDrawer.hidden = !nextOpen;
      els.settingsToggle.setAttribute('aria-expanded', String(nextOpen));
    });

    els.promptInput.addEventListener('input', () => {
      pasteWarningActive = false;
      controller.setRawInput(els.promptInput.value);
    });

    els.promptInput.addEventListener('paste', (event) => {
      const pasted = event.clipboardData ? event.clipboardData.getData('text') : '';
      if (!pasted) return;

      const snapshot = controller.getSnapshot();
      const result = window.EskayPanelCore.applyPasteWithLimit(
        els.promptInput.value,
        els.promptInput.selectionStart,
        els.promptInput.selectionEnd,
        pasted,
        snapshot.maxChars
      );

      if (result.truncated) {
        event.preventDefault();
        els.promptInput.value = result.nextText;
        if (typeof els.promptInput.setSelectionRange === 'function') {
          els.promptInput.setSelectionRange(result.cursorPosition, result.cursorPosition);
        }
        pasteWarningActive = true;
        controller.setRawInput(result.nextText);
        setInputNotice(result.warning, 'warning');
      }
    });

    els.promptInput.addEventListener('keydown', (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
        event.preventDefault();
        pasteWarningActive = false;
        controller.submit();
      }
    });

    els.expandBtn.addEventListener('click', () => {
      pasteWarningActive = false;
      controller.submit();
    });

    els.clarifyAnswer.addEventListener('input', () => {
      if (!els.clarifyError.hidden) {
        els.clarifyError.textContent = '';
        els.clarifyError.hidden = true;
      }
    });

    els.clarifyAnswer.addEventListener('keydown', (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
        event.preventDefault();
        controller.submitClarificationAnswer(els.clarifyAnswer.value);
      }
    });

    els.clarifySubmitBtn.addEventListener('click', () => {
      controller.submitClarificationAnswer(els.clarifyAnswer.value);
    });

    els.clarifySkipBtn.addEventListener('click', () => {
      controller.skipClarification();
    });

    els.clarifyDismissBtn.addEventListener('click', () => {
      controller.dismissClarification();
      els.promptInput.focus();
    });

    els.domainOverride.addEventListener('change', () => {
      controller.setDomainOverride(els.domainOverride.value);
    });

    els.regenerateBtn.addEventListener('click', () => {
      pasteWarningActive = false;
      controller.regenerate();
    });

    els.copyBtn.addEventListener('click', async () => {
      const res = await controller.copyMarkdown({
        writeText: (navigator && navigator.clipboard && typeof navigator.clipboard.writeText === 'function')
          ? (text) => navigator.clipboard.writeText(text)
          : null,
        fallbackCopy: fallbackExecCommandCopy
      });
      if (res.ok) {
        showToast('Copied structured prompt to clipboard.');
      } else {
        showToast(res.message || 'Copy failed.', true);
      }
    });

    els.exportBtn.addEventListener('click', () => {
      const markdown = controller.getAssembledMarkdown();
      if (!markdown) {
        showToast('Nothing to export yet.', true);
        return;
      }
      try {
        const snapshot = controller.getSnapshot();
        const filename = window.EskayPanelCore.buildExportFilename(snapshot.domainId);
        const blob = new Blob([markdown], { type: 'text/markdown;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        showToast(`Exported ${filename}.`);
      } catch (_) {
        showToast('Export failed.', true);
      }
    });

    els.saveDraftBtn.addEventListener('click', () => {
      const storage = getLocalStorageArea();
      const snapshot = controller.getSnapshot();
      const validation = window.EskayPanelCore.validatePromptInput(snapshot.rawInput, snapshot.maxChars);
      if (!storage || !validation.valid) return;
      try {
        storage.set({ [DRAFT_STORAGE_KEY]: snapshot.rawInput }, () => {
          if (chrome.runtime && chrome.runtime.lastError) {
            showToast('Could not save draft.', true);
            return;
          }
          els.draftBanner.hidden = false;
          showToast('Draft saved locally.');
        });
      } catch (_) {
        showToast('Could not save draft.', true);
      }
    });

    els.restoreDraftBtn.addEventListener('click', () => {
      const storage = getLocalStorageArea();
      if (!storage) return;
      storage.get([DRAFT_STORAGE_KEY], (result) => {
        if (chrome.runtime && chrome.runtime.lastError) return;
        const saved = result && result[DRAFT_STORAGE_KEY];
        if (typeof saved === 'string') {
          pasteWarningActive = false;
          els.promptInput.value = saved;
          controller.setRawInput(saved);
          showToast('Draft restored.');
        }
      });
    });

    els.discardDraftBtn.addEventListener('click', () => {
      const storage = getLocalStorageArea();
      if (!storage) return;
      storage.remove([DRAFT_STORAGE_KEY], () => {
        if (chrome.runtime && chrome.runtime.lastError) return;
        els.draftBanner.hidden = true;
        showToast('Saved draft discarded.');
      });
    });
  }

  async function init() {
    if (!window.EskayPanelCore || !window.EskayMockInferenceAdapter || !window.EskaySchemaSelector || !window.EskayAmbiguityGate) {
      showGlobalError('Required local extension modules failed to load.');
      return;
    }

    try {
      schemaPack = await loadLocalSchemaPack();
    } catch (err) {
      renderVersionMetadata(null);
      showGlobalError(err && err.message ? err.message : 'Unable to load local schema configuration.');
      els.expandBtn.disabled = true;
      return;
    }

    renderVersionMetadata(schemaPack);

    schemaSelector = window.EskaySchemaSelector.createSchemaSelector({
      schemaPack,
      validator: window.EskaySchemaValidator || null
    });
    populateDomainOverrideOptions();

    ambiguityGate = window.EskayAmbiguityGate.createAmbiguityGate({
      onEvent: (event) => {
        document.dispatchEvent(new CustomEvent('eskay:gate-event', { detail: event }));
      }
    });

    controller = window.EskayPanelCore.createPanelController({
      adapter: window.EskayMockInferenceAdapter,
      schemaPack,
      validator: window.EskaySchemaValidator || null,
      schemaSelector,
      ambiguityGate,
      onStateChange: render,
      onSectionEdit: (diff) => {
        document.dispatchEvent(new CustomEvent('eskay:section-edit', { detail: diff }));
      }
    });

    // Guarantee raw input starts blank on every open/reload (FR-INP-3).
    els.promptInput.value = '';
    bindEvents();
    checkForSavedDraft();
    render(controller.getSnapshot());
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
