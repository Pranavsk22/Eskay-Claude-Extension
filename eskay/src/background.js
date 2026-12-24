// background.js - Minimal MV3 service worker for Eskay v3 Side Panel lifecycle.
// Performs zero prompt processing, zero storage access, and zero network calls.
(() => {
  'use strict';

  const PANEL_PATH = 'panel.html';
  let onClickedBound = false;

  function setPopupFallback() {
    if (typeof chrome === 'undefined' || !chrome.action || typeof chrome.action.setPopup !== 'function') {
      return;
    }
    try {
      const result = chrome.action.setPopup({ popup: PANEL_PATH });
      if (result && typeof result.catch === 'function') {
        result.catch((err) => {
          console.warn('Eskay: failed to configure fallback popup:', err);
        });
      }
    } catch (err) {
      console.warn('Eskay: fallback popup API threw:', err);
    }
  }

  function bindOnClickedOpenSidePanel() {
    if (onClickedBound) return;
    if (typeof chrome === 'undefined' || !chrome.action || !chrome.action.onClicked) return;

    onClickedBound = true;
    chrome.action.onClicked.addListener((tab) => {
      if (!chrome.sidePanel || typeof chrome.sidePanel.open !== 'function') {
        setPopupFallback();
        return;
      }
      const target = tab && typeof tab.windowId === 'number' ? { windowId: tab.windowId } : undefined;
      if (!target) return;
      try {
        const result = chrome.sidePanel.open(target);
        if (result && typeof result.catch === 'function') {
          result.catch((err) => {
            console.warn('Eskay: failed to open side panel:', err);
          });
        }
      } catch (err) {
        console.warn('Eskay: sidePanel.open threw:', err);
      }
    });
  }

  function configurePanelSurface() {
    if (typeof chrome === 'undefined') return;

    if (chrome.sidePanel && typeof chrome.sidePanel.setPanelBehavior === 'function') {
      try {
        const result = chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true });
        if (result && typeof result.catch === 'function') {
          result.catch((err) => {
            console.warn('Eskay: setPanelBehavior rejected; attempting fallback:', err);
            if (typeof chrome.sidePanel.open === 'function') {
              bindOnClickedOpenSidePanel();
            } else {
              setPopupFallback();
            }
          });
        }
        return;
      } catch (err) {
        console.warn('Eskay: setPanelBehavior threw; attempting fallback:', err);
      }
    }

    if (chrome.sidePanel && typeof chrome.sidePanel.open === 'function') {
      bindOnClickedOpenSidePanel();
      return;
    }

    // Older Chromium without chrome.sidePanel: fall back cleanly to standalone popup.
    setPopupFallback();
  }

  if (typeof chrome !== 'undefined' && chrome.runtime) {
    if (chrome.runtime.onInstalled && typeof chrome.runtime.onInstalled.addListener === 'function') {
      chrome.runtime.onInstalled.addListener(configurePanelSurface);
    }
    if (chrome.runtime.onStartup && typeof chrome.runtime.onStartup.addListener === 'function') {
      chrome.runtime.onStartup.addListener(configurePanelSurface);
    }
  }

  configurePanelSurface();
})();
