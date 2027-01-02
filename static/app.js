/* L-VIDEO 前端：原生 JavaScript，无构建步骤。 */

(() => {
  'use strict';

  const FALLBACK_POLL_MS = 15000;

  const SVG = {
    play: '<svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true"><path d="M8 5.8v12.4l10.2-6.2z" fill="currentColor"/></svg>',
    pause: '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><rect x="6.5" y="5" width="3.6" height="14" rx="1" fill="currentColor"/><rect x="13.9" y="5" width="3.6" height="14" rx="1" fill="currentColor"/></svg>',
    volume: '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M4 9.5v5h3.4l4.4 3.7V5.8L7.4 9.5z" fill="currentColor"/><path d="M15.2 9.3a4 4 0 0 1 0 5.4M17.6 7a7.3 7.3 0 0 1 0 10" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>',
    mute: '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M4 9.5v5h3.4l4.4 3.7V5.8L7.4 9.5z" fill="currentColor"/><path d="m15.2 9.4 5 5.2M20.2 9.4l-5 5.2" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>',
    fullscreen: '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M4.5 9V4.5H9M15 4.5h4.5V9M19.5 15v4.5H15M9 19.5H4.5V15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    exitFullscreen: '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M9 4.5V9H4.5M19.5 9H15V4.5M15 19.5V15h4.5M4.5 15H9v4.5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    film: '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><rect x="3.5" y="4.5" width="17" height="15" rx="2" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M8 4.8v14.4M16 4.8v14.4M3.8 9h4M3.8 15h4M16.2 9h4M16.2 15h4" fill="none" stroke="currentColor" stroke-width="1.4"/></svg>',
    link: '<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><path d="M10.1 13.9a4.3 4.3 0 0 0 6 0l2.4-2.4a4.3 4.3 0 0 0-6.1-6.1l-1.4 1.4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/><path d="M13.9 10.1a4.3 4.3 0 0 0-6 0l-2.4 2.4a4.3 4.3 0 0 0 6.1 6.1l1.4-1.4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
    folder: '<svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true"><path d="M3.7 7.3a2 2 0 0 1 2-2h4l2 2.2h6.6a2 2 0 0 1 2 2v7.2a2 2 0 0 1-2 2H5.7a2 2 0 0 1-2-2z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg>',
    star: '<svg viewBox="0 0 24 24" width="13" height="13" aria-hidden="true"><path d="m12 3.6 2.6 5.2 5.8.8-4.2 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.2-4.1 5.8-.8z" fill="currentColor"/></svg>',
    check: '<svg viewBox="0 0 24 24" width="12" height="12" aria-hidden="true"><path d="m5.2 12.5 4.3 4.2 9.3-9.4" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    cross: '<svg viewBox="0 0 24 24" width="12" height="12" aria-hidden="true"><path d="m7 7 10 10M17 7 7 17" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"/></svg>',
    playLarge: '<svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true"><path d="M9 6.4v11.2L18.8 12z" fill="currentColor"/></svg>',
    more: '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><circle cx="5.5" cy="12" r="1.6" fill="currentColor"/><circle cx="12" cy="12" r="1.6" fill="currentColor"/><circle cx="18.5" cy="12" r="1.6" fill="currentColor"/></svg>',
    info: '<svg viewBox="0 0 24 24" width="12" height="12" aria-hidden="true"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M12 10.2v5.2" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/><circle cx="12" cy="7.3" r="1" fill="currentColor"/></svg>',
  };

  const CODEC_LABELS = {
    h264: 'H.264', hevc: 'HEVC', h265: 'HEVC', av1: 'AV1', vp9: 'VP9',
    vp8: 'VP8', mpeg4: 'MPEG-4', mpeg2video: 'MPEG-2', vc1: 'VC-1',
    wmv3: 'WMV3', theora: 'Theora', flv1: 'FLV1', rv40: 'RealVideo 4',
    mjpeg: 'MJPEG', prores: 'ProRes', dnxhd: 'DNxHD',
  };
  const AUDIO_LABELS = {
    aac: 'AAC', ac3: 'AC-3', eac3: 'E-AC-3', dts: 'DTS', truehd: 'Dolby TrueHD',
    flac: 'FLAC', mp3: 'MP3', opus: 'Opus', vorbis: 'Vorbis', alac: 'ALAC',
    pcm_s16le: 'PCM', pcm_s24le: 'PCM', pcm_s32le: 'PCM', wmav2: 'WMA',
    aac_latm: 'AAC',
  };
  const FACT_CATEGORY_LABELS = {
    year: '年份',
    duration: '时长',
    rating: '评分',
    resolution: '分辨率',
    hdr: 'HDR',
    codec: '视频编码',
    audio: '音频',
    genre: '类型',
  };

  // 只有含假名的标题才需要日文→中文翻译；客户端先过滤，避免无谓请求。
  const TITLE_KANA_RE = /[\u3040-\u309f\u30a0-\u30ff\u31f0-\u31ff\uff66-\uff9f]/;
  const TITLE_TRANSLATION_BATCH_SIZE = 20;
  const TITLE_TRANSLATION_DEBOUNCE_MS = 150;

  const els = {};
  const state = {
    status: null,
    library: null,
    libraryLoaded: false,
    instanceId: null,
    loading: true,
    items: [],
    filtered: [],
    revision: -1,
    sort: 'added',
    query: '',
    selectedId: null,
    viewStack: [],
    fetchInFlight: false,
    scanRequest: false,
    updateBusy: false,
    eventsConnected: null,
    eventsOpenedOnce: false,
    eventSource: null,
    fallbackPolling: false,
    statusReturnFocus: null,
    deleteTarget: null,
    deleteBusy: false,
    deleteReturnFocus: null,
    settings: null,
    settingsLoaded: false,
    settingsDirty: false,
    settingsBusy: false,
    settingsTesting: null,
    settingsDiscovering: null,
    settingsReturnFocus: null,
    cardMenu: null,
    player: null,
    playSeq: 0,
    toastTimer: null,
    titleCollator: new Intl.Collator('zh-Hans-CN', { numeric: true, sensitivity: 'base' }),
    emptyRootsRendered: '',
    mediaType: '影视',
    linkSyncSummary: { pending: 0 },
    linkSyncPending: [],
    linkSyncTaskErrors: [],
    linkSyncRequest: 0,
    linkSyncBusyKey: null,
    linkSyncReturnFocus: null,
    manga: null,
    mangaLoaded: false,
    mangaLoading: false,
    mediaPage: 1,
    mangaPage: 1,
    mediaPageCount: 1,
    mangaPageCount: 1,
    mediaPageSize: 20,
    mangaPageSize: 20,
    mangaFetchInFlight: false,
    mangaReloadQueued: false,
    mangaError: null,
    mangaItems: [],
    mangaFiltered: [],
    mangaRevision: -1,
    mangaReader: null,
    mangaReaderRequest: 0,
    seriesKey: null,
    seriesTrigger: null,
    organizeKind: 'anime',
    organizePreview: null,
    organizeBusy: false,
    organizeRequest: 0,
    translationCache: new Map(),
    translationQueued: new Set(),
    translationAttempted: new Set(),
    translationTimer: null,
    translationBusy: false,
    titleObserver: null,
  };

  document.addEventListener('DOMContentLoaded', init);

  function cacheElements() {
    const ids = [
      'gpuPill', 'gpuName', 'updateButton', 'searchInput', 'searchClear', 'librarySummary',
      'mediaSwitch', 'pageTitle', 'organizeButton', 'mangaLibrary', 'mangaGrid', 'mangaEmpty',
      'mangaNoResults', 'mangaSkeleton', 'mangaClearSearchBtn', 'mangaReaderDialog',
      'mangaReaderClose', 'mangaReaderTitle', 'mangaReaderMeta', 'mangaPages', 'organizeDialog',
      'seriesDialog', 'seriesClose', 'seriesTitle', 'seriesMeta', 'seriesPlayAll', 'seriesProgress',
      'seriesEpisodes', 'mediaPagination', 'mediaPrev', 'mediaPageInfo', 'mediaNext',
      'mangaPagination', 'mangaPrev', 'mangaPageInfo', 'mangaNext',
      'linkSyncBanner', 'linkSyncBannerTitle', 'linkSyncBannerText',
      'linkSyncDialog', 'linkSyncClose', 'linkSyncRefresh', 'linkSyncSummary',
      'linkSyncWarning', 'linkSyncList', 'linkSyncStatus',
      'organizeClose', 'organizeSource', 'organizeSummary', 'organizeList', 'organizePreview',
      'organizeRun', 'organizeStatus',
      'scanState', 'scanText', 'sortSelect', 'refreshBtn', 'skeletonGrid',
      'emptyState', 'noResults', 'mediaGrid', 'emptyRootList', 'emptyStatusBtn',
      'emptyWatchLabel', 'clearSearchBtn', 'detailLayer',
      'detailSheet', 'detailClose', 'detailHeroBg', 'detailPosterWrap',
      'detailPosterFallback', 'detailPoster', 'detailKicker', 'detailTitle',
      'detailOriginal', 'detailFacts', 'playPrimary', 'playPrimaryIcon',
      'playPrimaryText', 'qualityControl', 'qualitySelect',
      'deletePrimary',
      'detailOverview', 'detailSpecs', 'detailPath', 'copyPath',
      'categoryLayer', 'categorySheet', 'categoryBack', 'categoryKicker',
      'categoryTitle', 'categorySummary', 'categoryBody', 'categoryEmpty',
      'categoryGrid',
      'statusLayer', 'statusSheet', 'statusClose', 'statusBody', 'playerLayer',
      'playerStage', 'playerVideo', 'playerClose', 'playerKicker', 'playerTitle', 'playerBadges',
      'playerSubtitle', 'playerRateBadge', 'playerSubtitleControl', 'playerSubtitleBtn',
      'playerSubtitleIcon', 'playerSubtitleMenu', 'playerSubtitleList', 'playerSubtitleDelay',
      'playerSubtitleOffsetLabel',
      'playerControls', 'playerTimeline', 'playerSeek', 'playerBuffered', 'playerPlayed',
      'playerTimelineThumb', 'playerPlayToggle', 'playerPlayIcon', 'playerCurrent',
      'playerDuration', 'playerQuality', 'playerMute', 'playerMuteIcon', 'playerFullscreen',
      'playerFullscreenIcon',
      'playerLoading', 'playerLoadingTitle', 'playerLoadingSub', 'playerStart',
      'playerError', 'playerErrorTitle', 'playerErrorDetail', 'playerRetry',
      'playerErrorClose', 'playerBuffering', 'playerInfo', 'playerInfoClose',
      'playerInfoBody', 'toast', 'toastText',
      'deleteDialog', 'deleteDialogFile', 'deleteDialogNote', 'deleteDialogHint', 'deleteDialogCascadeWrap',
      'deleteDialogCascade', 'deleteDialogError', 'deleteCancel', 'deleteConfirm',
      'settingsButton', 'settingsDialog', 'settingsClose', 'settingsForm', 'settingsDeleteSource',
      'settingsTrUrl', 'settingsTrUser', 'settingsTrPass', 'settingsTrClearWrap', 'settingsTrClear', 'settingsAutoTr', 'settingsTestTr',
      'settingsQbUrl', 'settingsQbUser', 'settingsQbPass', 'settingsQbClearWrap', 'settingsQbClear', 'settingsAutoQb', 'settingsTestQb',
      'settingsMdcUrl', 'settingsMdcUser', 'settingsMdcPass', 'settingsMdcClearWrap', 'settingsMdcClear', 'settingsAutoMdc',
      'settingsTestMdc', 'settingsSourceInfo', 'settingsError', 'settingsStatus',
      'settingsSave', 'settingsDone', 'settingsTestSection', 'settingsTestTitle', 'settingsTestSummary',
      'settingsTestTableWrap', 'settingsTestTable', 'settingsTestTableBody', 'settingsTestEmpty',
      'cardMenu', 'cardMenuPlay', 'cardMenuDetail', 'cardMenuDelete',
    ];
    for (const id of ids) {
      els[id] = document.getElementById(id);
    }
    els.searchBox = els.searchInput.closest('.search-box');
    els.gpuLabel = els.gpuPill.querySelector('.gpu-label');
    els.topbar = document.querySelector('.topbar');
    els.main = document.querySelector('.main');
  }

  function init() {
    cacheElements();
    const savedSort = storageGet('fnplayer.sort', 'added');
    state.sort = ['added', 'title', 'year', 'duration'].includes(savedSort) ? savedSort : 'added';
    els.sortSelect.value = state.sort;
    const savedMediaType = storageGet('fnplayer.mediaType', '影视');
    state.mediaType = ['影视', '动漫', '漫画'].includes(savedMediaType) ? savedMediaType : '影视';
    bindEvents();
    updateMediaSwitch();
    updateSearchUI();
    render();
    void loadStatus({ silent: true });
    void loadLinkSyncSummary({ silent: true });
    void loadLibrary({ initial: true });
    if (isMangaMode()) {
      void loadManga();
      render();
    }
    connectEvents();
  }

  function isMangaMode() {
    return state.mediaType === '漫画';
  }

  function categoryLabel(value) {
    return value === '动漫' ? '动漫' : '影视';
  }

  function categoryItems() {
    return state.items.filter((item) => categoryLabel(item.category) === state.mediaType);
  }

  function updateMediaSwitch() {
    const buttons = els.mediaSwitch ? [...els.mediaSwitch.querySelectorAll('.media-switch-btn')] : [];
    for (const button of buttons) {
      const active = button.dataset.mediaType === state.mediaType;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-selected', active ? 'true' : 'false');
    }
    const manga = isMangaMode();
    if (els.mangaLibrary) els.mangaLibrary.hidden = !manga;
    if (els.skeletonGrid) els.skeletonGrid.hidden = true;
    if (els.emptyState) els.emptyState.hidden = true;
    if (els.noResults) els.noResults.hidden = true;
    if (els.mediaGrid) els.mediaGrid.hidden = true;
    if (els.scanState) els.scanState.hidden = manga;
    if (els.sortSelect) {
      const control = els.sortSelect.closest('.sort-control');
      if (control) control.hidden = manga;
    }
    if (els.pageTitle) els.pageTitle.textContent = manga ? '我的漫画库' : '我的媒体库';
    if (els.searchInput) {
      els.searchInput.placeholder = manga ? '搜索漫画标题或系列…' : '搜索片名、剧名或文件名…';
    }
    if (els.organizeButton) {
      els.organizeButton.textContent = '入库整理';
    }
  }

  function switchMediaType(value) {
    if (!['影视', '动漫', '漫画'].includes(value) || value === state.mediaType) return;
    state.mediaType = value;
    storageSet('fnplayer.mediaType', value);
    state.mediaPage = 1;
    state.mangaPage = 1;
    closeCardMenu({ restoreFocus: false });
    updateMediaSwitch();
    updateSearchUI();
    if (isMangaMode() && !state.mangaLoaded) {
      void loadManga();
      render();
    } else {
      render();
    }
  }

  function storageGet(key, fallback) {
    try {
      const value = window.localStorage.getItem(key);
      return value === null ? fallback : value;
    } catch (error) {
      return fallback;
    }
  }

  function storageSet(key, value) {
    try {
      window.localStorage.setItem(key, value);
    } catch (error) {
      /* 隐私模式下忽略 */
    }
  }

  // 每页目标约 20 张，但页大小会按网格的实际列数向上取整到整行，
  // 例如宽屏 11 列时每页 22 张，避免每页末尾固定空出两个位置。
  const PAGE_TARGET = 20;

  function gridColumnCount(grid) {
    if (!grid || !grid.isConnected) return 1;
    const style = window.getComputedStyle(grid);
    if (style.display === 'none') return 1;
    const probe = document.createElement('div');
    probe.style.cssText = 'width: 1px; height: 1px; visibility: hidden; pointer-events: none;';
    grid.appendChild(probe);
    const tracks = (window.getComputedStyle(grid).gridTemplateColumns || '').trim();
    probe.remove();
    if (!tracks || tracks === 'none') return 1;
    return Math.max(1, tracks.split(/\s+/).length);
  }

  function pageSizeForGrid(grid) {
    const columns = gridColumnCount(grid);
    return columns * Math.max(1, Math.ceil(PAGE_TARGET / columns));
  }

  let gridReflowTimer = null;

  function scheduleGridReflow() {
    if (gridReflowTimer) window.clearTimeout(gridReflowTimer);
    gridReflowTimer = window.setTimeout(() => {
      gridReflowTimer = null;
      const manga = isMangaMode();
      const grid = manga ? els.mangaGrid : els.mediaGrid;
      if (!grid || grid.hidden || grid.offsetParent === null) return;
      const oldSize = manga ? state.mangaPageSize : state.mediaPageSize;
      const nextSize = pageSizeForGrid(grid);
      if (nextSize === oldSize) return;
      // 列数变化时保持当前页第一张卡片仍然可见。
      const oldPage = manga ? state.mangaPage : state.mediaPage;
      const nextPage = Math.floor(((oldPage - 1) * oldSize) / nextSize) + 1;
      if (manga) state.mangaPage = nextPage;
      else state.mediaPage = nextPage;
      render();
    }, 160);
  }

  function makeEl(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function clearNode(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  // ---- 标题翻译 ----

  function hasKana(text) {
    return typeof text === 'string' && TITLE_KANA_RE.test(text);
  }

  function cachedTitleTranslation(text) {
    if (text === null || text === undefined) return '';
    return state.translationCache.get(String(text)) || '';
  }

  // 画面文字使用译文，但原始标题仍保留在 data 属性和 state.items 中，
  // 搜索、文件名和路径都不受影响。
  function setTitleText(element, text, { eager = false } = {}) {
    if (!element) return element;
    const original = text === null || text === undefined ? '' : String(text);
    element.textContent = state.translationCache.get(original) || original;
    if (hasKana(original)) {
      element.dataset.i18nSource = original;
      if (eager) queueTitleTranslation(original);
    } else {
      delete element.dataset.i18nSource;
    }
    return element;
  }

  function queueTitleTranslation(text) {
    const original = text === null || text === undefined ? '' : String(text);
    if (!original || !hasKana(original)) return;
    if (state.translationCache.has(original)
      || state.translationAttempted.has(original)
      || state.translationQueued.has(original)) return;
    state.translationQueued.add(original);
    if (state.translationTimer === null) {
      state.translationTimer = window.setTimeout(() => {
        state.translationTimer = null;
        void flushTitleTranslations();
      }, TITLE_TRANSLATION_DEBOUNCE_MS);
    }
  }

  async function flushTitleTranslations() {
    if (state.translationBusy || state.translationQueued.size === 0) return;
    state.translationBusy = true;
    try {
      while (state.translationQueued.size > 0) {
        const batch = [];
        for (const text of state.translationQueued) {
          batch.push(text);
          if (batch.length >= TITLE_TRANSLATION_BATCH_SIZE) break;
        }
        if (batch.length === 0) break;
        for (const text of batch) {
          state.translationQueued.delete(text);
          state.translationAttempted.add(text);
        }
        let data = null;
        try {
          data = await api('/api/translate', {
            method: 'POST',
            body: { texts: batch },
            timeoutMs: 20000,
          });
        } catch (error) {
          // 网络错误时放弃本次请求，不阻塞页面；下次渲染时可见标题可重新尝试。
          for (const text of batch) state.translationAttempted.delete(text);
          state.translationQueued.clear();
          break;
        }
        const translations = data && data.translations && typeof data.translations === 'object'
          ? data.translations
          : null;
        if (!translations) continue;
        let updated = false;
        for (const text of batch) {
          const translated = translations[text];
          if (typeof translated === 'string' && translated.trim() && translated !== text) {
            state.translationCache.set(text, translated);
            updated = true;
          }
        }
        if (updated) applyCachedTitleTranslations();
      }
    } finally {
      state.translationBusy = false;
      if (state.translationQueued.size > 0 && state.translationTimer === null) {
        state.translationTimer = window.setTimeout(() => {
          state.translationTimer = null;
          void flushTitleTranslations();
        }, TITLE_TRANSLATION_DEBOUNCE_MS);
      }
    }
  }

  function applyCachedTitleTranslations() {
    const nodes = document.querySelectorAll('[data-i18n-source]');
    for (const node of nodes) {
      const source = node.dataset.i18nSource;
      if (!source) continue;
      const translated = state.translationCache.get(source);
      if (translated && node.textContent !== translated) node.textContent = translated;
    }
  }

  function onTitleIntersection(entries) {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      const source = entry.target.dataset.i18nSource;
      if (!source || !hasKana(source)) continue;
      if (state.translationCache.has(source) || state.translationAttempted.has(source)) continue;
      queueTitleTranslation(source);
    }
  }

  // 每次重渲染后断开旧观察目标，只观察当前 DOM 中的标题节点，
  // 避免卡片被替换后仍被 IntersectionObserver 持有。
  function refreshTitleObserver() {
    if (!('IntersectionObserver' in window)) {
      queueVisibleTitlesFallback();
      return;
    }
    if (!state.titleObserver) {
      state.titleObserver = new IntersectionObserver(onTitleIntersection, {
        rootMargin: '200px 0px',
      });
    } else {
      state.titleObserver.disconnect();
    }
    const nodes = document.querySelectorAll('[data-i18n-source]');
    for (const node of nodes) {
      const source = node.dataset.i18nSource;
      if (!source || !hasKana(source)) continue;
      if (state.translationCache.has(source) || state.translationAttempted.has(source)) continue;
      state.titleObserver.observe(node);
    }
  }

  function queueVisibleTitlesFallback() {
    const nodes = document.querySelectorAll('[data-i18n-source]');
    const viewportHeight = window.innerHeight || document.documentElement.clientHeight || 0;
    for (const node of nodes) {
      const source = node.dataset.i18nSource;
      if (!source || !hasKana(source)) continue;
      if (state.translationCache.has(source) || state.translationAttempted.has(source)) continue;
      const rect = node.getBoundingClientRect();
      if (rect.width === 0 && rect.height === 0) continue;
      if (rect.bottom < -200 || rect.top > viewportHeight + 200) continue;
      queueTitleTranslation(source);
    }
  }

  // ---- 网络 ----

  async function api(url, options = {}) {
    const {
      method = 'GET',
      body,
      signal,
      timeoutMs = 12000,
      headers = {},
    } = options;
    const controller = new AbortController();
    let timedOut = false;
    const timer = window.setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, timeoutMs);
    const abortHandler = () => controller.abort();
    if (signal) {
      if (signal.aborted) controller.abort();
      else signal.addEventListener('abort', abortHandler, { once: true });
    }
    let response;
    try {
      const fetchOptions = {
        method,
        signal: controller.signal,
        cache: 'no-store',
        headers: { ...headers },
      };
      if (body !== undefined) {
        fetchOptions.body = typeof body === 'string' ? body : JSON.stringify(body);
        if (!fetchOptions.headers['Content-Type']) {
          fetchOptions.headers['Content-Type'] = 'application/json';
        }
      }
      response = await fetch(url, fetchOptions);
    } catch (error) {
      if (error && error.name === 'AbortError' && timedOut) {
        throw new Error('请求超时，请稍后重试');
      }
      throw error;
    } finally {
      window.clearTimeout(timer);
      if (signal) signal.removeEventListener('abort', abortHandler);
    }
    const contentType = response.headers.get('content-type') || '';
    let data = null;
    if (contentType.includes('application/json')) {
      try {
        data = await response.json();
      } catch (error) {
        data = null;
      }
    }
    if (!response.ok) {
      const message = (data && (data.error || data.message)) || `请求失败（HTTP ${response.status}）`;
      const error = new Error(message);
      error.status = response.status;
      throw error;
    }
    return data;
  }

  async function loadStatus({ silent = false } = {}) {
    try {
      const data = await api('/api/status', { timeoutMs: 10000 });
      applyStatus(data);
    } catch (error) {
      if (!state.status) {
        els.gpuPill.classList.remove('is-on', 'is-off', 'is-pending');
        els.gpuPill.classList.add('is-off');
        els.gpuName.textContent = '服务未连接';
        els.gpuLabel.textContent = '解码引擎';
      }
      if (!silent) showToast(error.message || '读取运行状态失败');
    }
  }

  function connectEvents() {
    if (!('EventSource' in window)) {
      // 极老浏览器没有 SSE 时，保留低频兜底；正常浏览器不会走这里。
      state.fallbackPolling = true;
      state.eventsConnected = true;
      window.setInterval(() => {
        if (!document.hidden) void loadLibrary({ silent: true });
      }, FALLBACK_POLL_MS);
      window.setInterval(() => {
        if (!document.hidden) void loadStatus({ silent: true });
      }, 60000);
      window.setInterval(() => {
        if (!document.hidden && isMangaMode()) void loadManga({ silent: true });
      }, FALLBACK_POLL_MS);
      window.setInterval(() => {
        if (!document.hidden) void loadLinkSyncSummary({ silent: true });
      }, FALLBACK_POLL_MS);
      return;
    }
    const source = new EventSource('/api/events');
    state.eventSource = source;
    source.addEventListener('library', (event) => {
      try {
        const data = JSON.parse(event.data);
        state.eventsConnected = true;
        applyLibrary(data, {});
        updateScanUI();
      } catch (error) {
        console.warn('媒体库事件解析失败', error);
      }
    });
    source.addEventListener('scan', (event) => {
      try {
        applyScanEvent(JSON.parse(event.data));
      } catch (error) {
        console.warn('监听状态解析失败', error);
      }
    });
    source.addEventListener('manga', (event) => {
      let data = null;
      try {
        data = JSON.parse(event.data);
      } catch (error) {
        console.warn('漫画自动入库事件解析失败', error);
      }
      // 自动入库后重新拉取漫画目录；如果当前请求还没结束，loadManga 会排队再取一次。
      void loadManga({ force: true, silent: true });
      if (!els.statusLayer.hidden) void loadStatus({ silent: true });
      if (isMangaMode() && data && (data.linked || data.extracted)) {
        showToast(
          `已自动入库漫画：新增 ${Number(data.linked) || 0} 个，解压 ${Number(data.extracted) || 0} 页`,
          3500
        );
      }
    });
    source.addEventListener('link-sync', (event) => {
      try {
        updateLinkSyncBanner(JSON.parse(event.data));
      } catch (error) {
        console.warn('待确认删除事件解析失败', error);
      }
    });
    source.onopen = () => {
      const reconnect = state.eventsOpenedOnce;
      state.eventsConnected = true;
      state.eventsOpenedOnce = true;
      if (reconnect || !state.status) void loadStatus({ silent: true });
      if (reconnect) void loadLinkSyncSummary({ silent: true });
      updateScanUI();
    };
    source.onerror = () => {
      state.eventsConnected = false;
      updateScanUI();
    };
  }

  function scanFields(raw) {
    const source = raw || {};
    return {
      scanning: Boolean(source.scanning),
      last_scan: Number(source.last_scan) || 0,
      scan_error: source.scan_error || null,
      watch_mode: source.watch_mode || 'inotify',
      watch_error: source.watch_error || null,
      settle_seconds: Number(source.settle_seconds) || 1.5,
      pending_new: Number(source.pending_new) || 0,
    };
  }

  function applyScanEvent(scan) {
    if (!scan) return;
    const fields = scanFields(scan);
    if (state.library) {
      state.library.scan = { ...(state.library.scan || {}), ...fields };
    }
    if (state.status) {
      state.status.scan = { ...(state.status.scan || {}), ...fields };
    }
    updateScanUI();
    renderSummary();
  }

  async function loadLibrary({ initial = false, force = false } = {}) {
    if (state.fetchInFlight) return;
    state.fetchInFlight = true;
    try {
      const data = await api('/api/library', { timeoutMs: 15000 });
      applyLibrary(data, { initial, force });
    } catch (error) {
      if (initial) {
        state.loading = false;
        state.libraryLoaded = false;
        render();
      }
      updateScanUI();
    } finally {
      state.fetchInFlight = false;
    }
  }

  async function loadManga({ initial = false, force = false, silent = false } = {}) {
    if (state.mangaFetchInFlight) {
      if (force) state.mangaReloadQueued = true;
      return;
    }
    state.mangaFetchInFlight = true;
    if (!state.mangaLoaded) state.mangaLoading = true;
    try {
      const data = await api('/api/manga', { timeoutMs: 30000 });
      applyManga(data, { initial, force });
    } catch (error) {
      state.mangaLoading = false;
      state.mangaError = (error && error.message) || '读取漫画目录失败';
      state.mangaLoaded = true;
      if (isMangaMode()) render();
      if (!initial && !silent) showToast(state.mangaError);
    } finally {
      state.mangaFetchInFlight = false;
      if (state.mangaReloadQueued) {
        state.mangaReloadQueued = false;
        void loadManga({ force: true, silent: true });
      }
    }
  }

  function applyManga(data, { force = false } = {}) {
    if (!data || !Array.isArray(data.items)) return;
    const revision = typeof data.revision === 'number' ? data.revision : state.mangaRevision;
    if (!force && state.mangaLoaded && revision < state.mangaRevision) return;
    state.manga = data;
    state.mangaItems = data.items;
    state.mangaRevision = revision;
    state.mangaLoaded = true;
    state.mangaLoading = false;
    state.mangaError = null;
    if (isMangaMode()) render();
  }

  // ---- 应用数据 ----

  function applyStatus(status) {
    if (!status) return;
    state.status = status;
    const gpu = status.gpu || {};
    const primary = gpu.primary;
    els.gpuPill.classList.remove('is-pending', 'is-on', 'is-off');
    if (gpu.available) {
      els.gpuPill.classList.add('is-on');
      els.gpuName.textContent = (primary && primary.short) || gpu.short || 'GPU 可用';
      els.gpuLabel.textContent = '硬解引擎';
      els.gpuPill.title = `${(primary && primary.decoder) || gpu.label || 'GPU 硬解'} · 点击查看运行状态`;
    } else {
      els.gpuPill.classList.add('is-off');
      els.gpuName.textContent = 'GPU 不可用';
      els.gpuLabel.textContent = '解码回退';
      els.gpuPill.title = '未检测到可用 GPU，点击查看详情';
    }
    const update = status.update || {};
    els.updateButton.hidden = !update.enabled;
    els.updateButton.disabled = Boolean(state.updateBusy) || update.writable === false;
    els.updateButton.title = update.writable === false
      ? '应用目录不可写，更新不可用'
      : '检查并更新代码';
    if (!els.statusLayer.hidden) renderStatus();
    if (!els.detailLayer.hidden && state.selectedId) {
      const item = findItem(state.selectedId);
      if (item) updateDetailState(item);
    }
  }

  function applyLibrary(data, { initial = false, force = false } = {}) {
    if (!data || !Array.isArray(data.items)) return;
    data.scan = scanFields(data);
    const incomingInstance = data.instance_id || state.instanceId || 'default';
    const instanceChanged = Boolean(state.instanceId) && incomingInstance !== state.instanceId;
    if (!state.libraryLoaded) {
      state.libraryLoaded = true;
    } else if (!instanceChanged && typeof data.revision === 'number' && data.revision < state.revision) {
      // 手动读取与 SSE 可能同时返回；同一个服务实例只接受不低于当前版本号的快照。
      return;
    }

    if (!state.instanceId) state.instanceId = incomingInstance;
    const firstData = state.library === null || instanceChanged;
    const previousIds = new Set(state.items.map((item) => item.id));
    const revisionChanged = firstData || data.revision !== state.revision;
    const changed = revisionChanged || force;

    state.library = data;
    state.instanceId = incomingInstance;
    state.loading = false;
    if (state.status) state.status.scan = data.scan;
    state.revision = typeof data.revision === 'number' ? data.revision : state.revision;
    updateRootList();
    updateScanUI();

    if (!changed) {
      renderSummary();
      return;
    }

    const incoming = data.items;
    if (!firstData && !initial) {
      const addedCount = incoming.reduce((count, item) => count + (previousIds.has(item.id) ? 0 : 1), 0);
      if (addedCount > 0 && !state.player) {
        showToast(`发现 ${addedCount} 个新视频`);
      }
    }
    state.items = incoming;
    if (state.cardMenu && !incoming.some((item) => item.id === state.cardMenu.item.id)) {
      closeCardMenu({ restoreFocus: false });
    }
    const previousStackLength = state.viewStack.length;
    state.viewStack = state.viewStack.filter(
      (entry) => entry.type !== 'detail' || incoming.some((item) => item.id === entry.itemId)
    );
    const top = topView();
    if (state.viewStack.length !== previousStackLength || (top && top.type === 'category')) {
      showTopView({ focus: false });
    }
    render();
  }

  function applyScanPayload(data) {
    if (!data || !Array.isArray(data.items)) return;
    applyLibrary(data, { force: true });
  }

  function updateRootList() {
    const roots = (state.library && state.library.roots) || (state.status && state.status.roots) || [];
    const signature = JSON.stringify(roots.map((root) => [root.path, root.exists]));
    if (signature === state.emptyRootsRendered) return;
    state.emptyRootsRendered = signature;
    clearNode(els.emptyRootList);
    for (const root of roots) {
      const chip = makeEl('span', `root-chip${root.exists === false ? ' is-missing' : ''}`);
      const icon = document.createElement('span');
      icon.innerHTML = SVG.folder;
      chip.appendChild(icon.firstElementChild || icon);
      const code = makeEl('code', '', root.path);
      code.title = root.path;
      chip.appendChild(code);
      chip.title = root.exists === false ? `${root.path}（目录不存在或不可访问）` : root.path;
      els.emptyRootList.appendChild(chip);
    }
    if (!roots.length) {
      const chip = makeEl('span', 'root-chip', '未配置媒体目录');
      els.emptyRootList.appendChild(chip);
    }
  }

  function updateScanUI() {
    const scan = state.library && state.library.scan;
    const disconnected = state.eventsConnected === false;
    els.scanState.classList.toggle('is-scanning', Boolean(scan && scan.scanning && !disconnected));
    els.scanState.classList.toggle('has-error', Boolean(disconnected || (scan && scan.scan_error)));
    if (els.emptyWatchLabel) {
      if (state.fallbackPolling) {
        els.emptyWatchLabel.textContent = '浏览器定时检查中';
      } else if (scan && scan.watch_mode === 'polling') {
        els.emptyWatchLabel.textContent = '备用轮询中';
      } else {
        els.emptyWatchLabel.textContent = '实时监听中';
      }
    }
    if (disconnected) {
      els.scanText.textContent = '实时连接中断 · 正在重连';
      els.scanState.title = '与媒体库服务的实时连接已断开，正在自动重连';
    } else if (!state.library && state.loading) {
      els.scanText.textContent = '准备中';
      els.scanState.title = '正在读取媒体库';
    } else if (scan && scan.scanning) {
      els.scanText.textContent = '正在读取新文件…';
      els.scanState.title = '正在读取刚刚写入完成的文件';
    } else if (scan && scan.scan_error) {
      els.scanText.textContent = '读取有异常';
      els.scanState.title = scan.scan_error;
    } else if (scan && scan.watch_mode === 'polling') {
      els.scanText.textContent = scan.last_scan ? `备用轮询 · ${formatClock(scan.last_scan)}` : '备用轮询中';
      els.scanState.title = scan.watch_error || 'inotify 不可用，使用备用轮询';
    } else if (scan && scan.last_scan) {
      els.scanText.textContent = `已更新 · ${formatClock(scan.last_scan)}`;
      els.scanState.title = '实时监听中，有新文件会自动读取';
    } else {
      els.scanText.textContent = '正在监听';
      els.scanState.title = '正在监听新文件';
    }
    els.refreshBtn.disabled = state.scanRequest;
    if (state.scanRequest) {
      els.refreshBtn.classList.add('is-spinning');
    } else {
      els.refreshBtn.classList.remove('is-spinning');
    }
  }

  function formatClock(epochSeconds) {
    try {
      return new Date(epochSeconds * 1000).toLocaleTimeString('zh-CN', {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false,
      });
    } catch (error) {
      return '刚刚';
    }
  }

  function formatDateTime(epochSeconds) {
    try {
      return new Date(epochSeconds * 1000).toLocaleString('zh-CN', {
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
      });
    } catch (error) {
      return '—';
    }
  }

  function renderSummary() {
    let summary;
    if (isMangaMode()) {
      const total = state.mangaItems.length;
      const filtered = state.mangaFiltered.length;
      if (state.mangaLoading && !state.mangaLoaded) {
        summary = '正在读取漫画目录…';
      } else if (state.mangaError && total === 0) {
        summary = state.mangaError;
      } else if (total === 0) {
        summary = '还没有漫画，点击“入库整理”解压 ZIP/PDF。';
      } else if (state.query && filtered !== total) {
        summary = `找到 ${filtered} 本漫画（共 ${total} 本）`;
      } else {
        summary = `共 ${total} 本漫画 · 点击封面上下阅读`;
      }
      els.librarySummary.textContent = summary;
      return;
    }
    const total = categoryItems().length;
    const filtered = state.filtered.length;
    const scanning = Boolean(state.library && state.library.scan && state.library.scan.scanning);
    if (state.loading) {
      summary = '正在读取媒体目录…';
    } else if (!state.library) {
      summary = '无法连接媒体库服务，请确认程序仍在运行';
    } else if (total === 0) {
      summary = scanning ? '正在读取新文件…' : `还没有${state.mediaType}视频，正在实时监听新文件…`;
    } else if (state.query && filtered !== total) {
      summary = `找到 ${filtered} 个视频（共 ${total} 个）`;
    } else {
      const watchMode = (state.library.scan && state.library.scan.watch_mode) || 'inotify';
      const liveLabel = state.fallbackPolling
        ? '浏览器定时检查'
        : (watchMode === 'polling' ? '备用轮询检查' : '实时监听新文件');
      summary = `共 ${total} 个${state.mediaType}视频 · ${liveLabel}`;
    }
    els.librarySummary.textContent = summary;
  }

  function renderPagination(bar, prev, info, next, page, pageCount) {
    if (!bar) return;
    if (pageCount <= 1) {
      bar.hidden = true;
      prev.disabled = true;
      next.disabled = true;
      info.textContent = '';
      return;
    }
    bar.hidden = false;
    prev.disabled = page <= 1;
    next.disabled = page >= pageCount;
    info.textContent = `第 ${page} / ${pageCount} 页`;
  }

  function clampPage(page, pageCount) {
    return Math.min(Math.max(1, Number(page) || 1), Math.max(1, pageCount));
  }

  function mediaGridEntries(filtered) {
    if (state.mediaType !== '动漫') {
      return filtered.map((item) => ({ kind: 'item', item }));
    }
    const seriesMap = animeSeriesMap();
    const emittedSeries = new Set();
    const entries = [];
    for (const item of filtered) {
      const group = seriesMap && item.anime_series_key
        ? seriesMap.get(String(item.anime_series_key))
        : null;
      if (group && group.episodes.length >= 2) {
        if (!emittedSeries.has(group.key)) {
          emittedSeries.add(group.key);
          entries.push({ kind: 'series', group });
        }
      } else {
        entries.push({ kind: 'item', item });
      }
    }
    return entries;
  }

  function scrollToGrid(element) {
    if (!element) return;
    const rect = element.getBoundingClientRect();
    if (rect.top < 0) {
      window.scrollTo({ top: Math.max(0, window.scrollY + rect.top - 90), behavior: 'smooth' });
    }
  }

  // ---- 卡片 ----

  function getFilteredItems() {
    let list = categoryItems();
    if (state.query) {
      const tokens = state.query.toLowerCase().split(/\s+/).filter(Boolean);
      list = list.filter((item) => {
        const haystack = [
          item.title,
          item.original_title,
          item.series_title,
          item.anime_series_title,
          cachedTitleTranslation(item.title),
          cachedTitleTranslation(item.original_title),
          cachedTitleTranslation(item.series_title),
          cachedTitleTranslation(item.anime_series_title),
          item.filename,
          item.path,
        ].filter(Boolean).join(' ').toLowerCase();
        return tokens.every((token) => haystack.includes(token));
      });
    }
    return sortLibraryItems(list);
  }

  function sortLibraryItems(list) {
    const sorted = [...list];
    const sort = state.sort;
    if (sort === 'title') {
      sorted.sort((a, b) => state.titleCollator.compare(a.title || '', b.title || ''));
    } else if (sort === 'year') {
      sorted.sort((a, b) => {
        const ay = Number(a.year) || 0;
        const by = Number(b.year) || 0;
        if (ay !== by) return by - ay;
        return state.titleCollator.compare(a.title || '', b.title || '');
      });
    } else if (sort === 'duration') {
      sorted.sort((a, b) => {
        const ad = Number((a.media && a.media.duration) || 0);
        const bd = Number((b.media && b.media.duration) || 0);
        if (ad !== bd) return bd - ad;
        return state.titleCollator.compare(a.title || '', b.title || '');
      });
    } else {
      sorted.sort((a, b) => {
        const diff = Number(b.added_at || 0) - Number(a.added_at || 0);
        if (diff !== 0) return diff;
        return state.titleCollator.compare(a.title || '', b.title || '');
      });
    }
    return sorted;
  }

  function createMangaCard(item) {
    const card = makeEl('button', 'manga-card');
    card.type = 'button';
    card.dataset.mangaId = item.id;
    card.setAttribute('aria-label', `阅读漫画 ${item.title || '未命名'}`);
    const cover = makeEl('span', 'manga-cover');
    const fallback = makeEl('span', 'manga-cover-fallback', firstVisibleChar(item.title));
    cover.appendChild(fallback);
    if (item.cover_url) {
      const image = document.createElement('img');
      image.alt = '';
      image.loading = 'lazy';
      image.decoding = 'async';
      let fallbackTried = false;
      image.addEventListener('load', () => image.classList.add('is-loaded'), { once: true });
      image.addEventListener('error', () => {
        if (!fallbackTried) {
          fallbackTried = true;
          image.src = `/api/manga/${encodeURIComponent(item.id)}/page/0`;
          return;
        }
        image.remove();
      });
      image.src = item.cover_url;
      cover.appendChild(image);
    }
    card.appendChild(cover);
    const titleNode = makeEl('span', 'manga-card-title');
    setTitleText(titleNode, item.title || '未命名');
    card.appendChild(titleNode);
    const meta = makeEl('span', 'manga-card-meta');
    if (item.series && item.series !== item.title) {
      const seriesNode = makeEl('span', 'manga-card-series');
      setTitleText(seriesNode, item.series);
      meta.appendChild(seriesNode);
      meta.appendChild(document.createTextNode(' · '));
    }
    meta.appendChild(document.createTextNode(`${Number(item.page_count) || 0} 页`));
    if (item.type === 'pdf') meta.appendChild(document.createTextNode(' · PDF'));
    card.appendChild(meta);
    return card;
  }

  function mangaFilteredItems() {
    const list = state.mangaItems;
    if (!state.query) return list;
    const tokens = state.query.toLowerCase().split(/\s+/).filter(Boolean);
    return list.filter((item) => {
      const haystack = [item.title, item.series, item.path]
        .concat([cachedTitleTranslation(item.title), cachedTitleTranslation(item.series)])
        .filter(Boolean)
        .join(' ')
        .toLowerCase();
      return tokens.every((token) => haystack.includes(token));
    });
  }

  function renderManga() {
    const filtered = mangaFilteredItems();
    state.mangaFiltered = filtered;
    const showSkeleton = state.mangaLoading && !state.mangaLoaded;
    const showEmpty = state.mangaLoaded && state.mangaItems.length === 0;
    const showNoResults = state.mangaLoaded && state.mangaItems.length > 0 && filtered.length === 0;
    els.mangaSkeleton.hidden = !showSkeleton;
    els.mangaEmpty.hidden = !showEmpty;
    els.mangaNoResults.hidden = !showNoResults;
    els.mangaGrid.hidden = showSkeleton || showEmpty || showNoResults;
    if (showSkeleton || showEmpty || showNoResults) {
      clearNode(els.mangaGrid);
      state.mangaPage = 1;
      state.mangaPageCount = 1;
      renderPagination(
        els.mangaPagination, els.mangaPrev, els.mangaPageInfo, els.mangaNext, 1, 1
      );
    } else {
      const pageSize = pageSizeForGrid(els.mangaGrid);
      state.mangaPageSize = pageSize;
      const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize));
      state.mangaPageCount = pageCount;
      state.mangaPage = clampPage(state.mangaPage, pageCount);
      const start = (state.mangaPage - 1) * pageSize;
      const pageItems = filtered.slice(start, start + pageSize);
      const fragment = document.createDocumentFragment();
      for (const item of pageItems) fragment.appendChild(createMangaCard(item));
      els.mangaGrid.replaceChildren(fragment);
      renderPagination(
        els.mangaPagination, els.mangaPrev, els.mangaPageInfo, els.mangaNext,
        state.mangaPage, pageCount
      );
    }
  }

  function closeMangaReader() {
    if (!els.mangaReaderDialog || !els.mangaReaderDialog.open) return;
    state.mangaReaderRequest += 1;
    state.mangaReader = null;
    els.mangaReaderDialog.close();
  }

  function mangaReaderMeta(item) {
    const parts = [];
    if (item.series && item.series !== item.title) parts.push(item.series);
    parts.push(`${Number(item.page_count) || 0} 页`);
    if (item.type === 'pdf') parts.push('PDF');
    return parts.join(' · ');
  }

  async function openMangaReader(itemId, trigger) {
    const summary = state.mangaItems.find((item) => item.id === itemId);
    if (!summary) return;
    state.mangaReaderRequest += 1;
    const request = state.mangaReaderRequest;
    state.mangaReader = { id: itemId, trigger };
    setTitleText(els.mangaReaderTitle, summary.title || '漫画', { eager: true });
    els.mangaReaderMeta.textContent = mangaReaderMeta(summary);
    els.mangaPages.replaceChildren(makeEl('div', 'manga-reader-empty', '正在读取页面…'));
    els.mangaPages.scrollTop = 0;
    if (!els.mangaReaderDialog.open) els.mangaReaderDialog.showModal();
    syncBodyLock();
    try {
      const detail = await api(`/api/manga/${encodeURIComponent(itemId)}`, { timeoutMs: 60000 });
      if (request !== state.mangaReaderRequest || !els.mangaReaderDialog.open) return;
      setTitleText(els.mangaReaderTitle, detail.title || summary.title || '漫画', { eager: true });
      els.mangaReaderMeta.textContent = mangaReaderMeta(detail);
      const pages = Array.isArray(detail.pages) ? detail.pages : [];
      if (pages.length === 0) {
        els.mangaPages.replaceChildren(makeEl('div', 'manga-reader-empty', '这本漫画没有可显示的页面'));
        return;
      }
      const fragment = document.createDocumentFragment();
      for (let index = 0; index < pages.length; index += 1) {
        const page = pages[index];
        const pageNode = makeEl('div', 'manga-page');
        const loader = makeEl('div', 'manga-page-loading');
        const image = document.createElement('img');
        image.alt = `${detail.title || summary.title || '漫画'} 第 ${index + 1} 页`;
        image.loading = index < 2 ? 'eager' : 'lazy';
        image.decoding = 'async';
        // 不要把懒加载图片设为 display:none；隐藏的图片不会触发浏览器加载。
        image.addEventListener('load', () => {
          loader.remove();
        }, { once: true });
        image.addEventListener('error', () => {
          image.style.display = 'none';
          loader.textContent = `第 ${index + 1} 页加载失败`;
        }, { once: true });
        image.src = page.url;
        pageNode.appendChild(image);
        pageNode.appendChild(loader);
        pageNode.appendChild(makeEl('span', 'manga-page-number', `${index + 1}/${pages.length}`));
        fragment.appendChild(pageNode);
      }
      els.mangaPages.replaceChildren(fragment);
    } catch (error) {
      if (request !== state.mangaReaderRequest) return;
      els.mangaPages.replaceChildren(
        makeEl('div', 'manga-reader-empty', (error && error.message) || '漫画读取失败')
      );
    }
  }

  function updateOrganizeTabs() {
    if (!els.organizeDialog) return;
    const tabs = [...els.organizeDialog.querySelectorAll('.organize-tab')];
    for (const tab of tabs) {
      const active = tab.dataset.organizeKind === state.organizeKind;
      tab.classList.toggle('is-active', active);
      tab.setAttribute('aria-selected', active ? 'true' : 'false');
    }
    const preview = state.organizePreview
      && state.organizePreview.kind === state.organizeKind
      ? state.organizePreview
      : null;
    const target = (preview && preview.target)
      || (state.organizeKind === 'anime' ? '/media/cartoon' : '/media/comics');
    const source = (preview && preview.source)
      || (state.organizeKind === 'anime' ? '/media/download/成人动漫' : '/media/download/成人漫画');
    clearNode(els.organizeSource);
    els.organizeSource.append(
      document.createTextNode('来源 '),
      makeEl('code', '', source),
      document.createTextNode(' → 目标 '),
      makeEl('code', '', target),
      document.createTextNode('（不会删除下载目录）')
    );
  }

  function organizeStatusLabel(status) {
    if (status === 'exists') return '已存在';
    if (status === 'conflict') return '冲突';
    return '新增';
  }

  function organizeStatusClass(status) {
    if (status === 'exists') return ' is-exists';
    if (status === 'conflict') return ' is-conflict';
    return '';
  }

  function appendOrganizeRow(fragment, path, subline, status) {
    const row = makeEl('div', 'organize-row');
    const pathNode = makeEl('div', 'organize-row-path', path || '');
    if (subline) pathNode.appendChild(makeEl('small', '', subline));
    row.appendChild(pathNode);
    row.appendChild(makeEl('span', `organize-row-state${organizeStatusClass(status)}`, organizeStatusLabel(status)));
    fragment.appendChild(row);
  }

  function renderOrganizePreview(data) {
    if (!data) return;
    updateOrganizeTabs();
    const available = data.available !== false;
    const summary = data.summary || {};
    if (!available) {
      els.organizeSummary.textContent = `来源目录不可用：${data.source || ''}`;
      els.organizeList.replaceChildren();
      return;
    }
    if (data.kind === 'manga') {
      els.organizeSummary.textContent = `共 ${summary.items || 0} 项；新增 ${summary.new || 0}，已存在 ${summary.exists || 0}，冲突 ${summary.conflicts || 0}；预计解压 ${summary.pages || 0} 页`;
      const fragment = document.createDocumentFragment();
      for (const item of (data.items || []).slice(0, 400)) {
        appendOrganizeRow(
          fragment,
          item.source || item.target || '',
          `目标 ${item.target || ''}${item.pages ? ` · ${item.pages} 页` : ''}`,
          item.status
        );
      }
      els.organizeList.replaceChildren(fragment);
    } else {
      els.organizeSummary.textContent = `共 ${summary.files || 0} 个文件；新增 ${summary.new || 0}，已存在 ${summary.exists || 0}，冲突 ${summary.conflicts || 0}；${summary.video_count || summary.videos || 0} 个视频；忽略 ${summary.ignored || 0} 项；清理旧硬链接 ${summary.removed || 0} 项`;
      const fragment = document.createDocumentFragment();
      const groups = data.groups || [];
      let count = 0;
      for (const group of groups) {
        for (const file of (group.files || [])) {
          if (count >= 400) break;
          appendOrganizeRow(
            fragment,
            file.source || '',
            `目标 ${file.target || ''}${file.size ? ` · ${formatBytes(file.size)}` : ''}`,
            file.status
          );
          count += 1;
        }
        if (count >= 400) break;
      }
      els.organizeList.replaceChildren(fragment);
    }
  }

  async function loadOrganizePreview() {
    if (!els.organizeDialog || state.organizeBusy) return;
    state.organizeRequest += 1;
    const request = state.organizeRequest;
    const kind = state.organizeKind;
    els.organizePreview.disabled = true;
    els.organizeRun.disabled = true;
    els.organizeStatus.textContent = '正在生成预览…';
    els.organizeStatus.classList.remove('is-error');
    els.organizeList.replaceChildren();
    try {
      const data = await api(`/api/organize/${kind}`, { timeoutMs: 300000 });
      if (request !== state.organizeRequest || kind !== state.organizeKind) return;
      state.organizePreview = data;
      renderOrganizePreview(data);
      els.organizeStatus.textContent = data.available === false ? '来源目录不可用' : '';
      els.organizeRun.disabled = data.available === false;
    } catch (error) {
      if (request !== state.organizeRequest) return;
      state.organizePreview = null;
      els.organizeSummary.textContent = '预览失败';
      els.organizeStatus.textContent = (error && error.message) || '预览失败';
      els.organizeStatus.classList.add('is-error');
    } finally {
      if (request === state.organizeRequest) {
        els.organizePreview.disabled = false;
      }
    }
  }

  async function applyOrganizeResult(kind, data) {
    if (kind === 'anime') {
      els.organizeStatus.textContent = `完成：新增硬链接 ${data.linked || 0} 个，跳过 ${data.skipped || 0} 个，清理旧硬链接 ${data.removed || 0} 个，冲突 ${(data.conflicts || []).length} 个。`;
    } else {
      els.organizeStatus.textContent = `完成：新增硬链接 ${data.linked || 0} 个，解压 ${data.extracted || 0} 页，跳过 ${data.skipped || 0} 个，冲突 ${(data.conflicts || []).length} 个。`;
    }
    const errors = data.errors || [];
    if (errors.length) {
      els.organizeStatus.textContent += ` 失败 ${errors.length} 项：${errors.slice(0, 3).join('；')}`;
      els.organizeStatus.classList.add('is-error');
    }
    if (kind === 'anime') {
      await loadLibrary({ silent: true });
    } else {
      await loadManga({ force: true });
    }
  }

  async function runOrganize() {
    if (state.organizeBusy) return;
    const kind = state.organizeKind;
    if (!state.organizePreview) {
      await loadOrganizePreview();
      if (!state.organizePreview) return;
    }
    if (state.organizePreview.available === false) return;
    state.organizeBusy = true;
    els.organizeRun.disabled = true;
    els.organizePreview.disabled = true;
    els.organizeStatus.textContent = kind === 'anime' ? '正在建立动漫硬链接…' : '正在后台解压漫画…可关闭窗口，任务会继续运行。';
    els.organizeStatus.classList.remove('is-error');
    state.organizeRequest += 1;
    const request = state.organizeRequest;
    try {
      const job = await api(`/api/organize/${kind}/start`, {
        method: 'POST',
        body: {},
        timeoutMs: 30000,
      });
      if (request !== state.organizeRequest) return;
      if (!job || !job.job_id) throw new Error('服务器没有返回整理任务');
      let finished = null;
      for (;;) {
        await wait(1200);
        if (request !== state.organizeRequest) return;
        const status = await api(`/api/organize/jobs/${encodeURIComponent(job.job_id)}`, {
          timeoutMs: 15000,
        });
        if (request !== state.organizeRequest) return;
        if (!status.running) {
          finished = status;
          break;
        }
        els.organizeStatus.textContent = kind === 'anime'
          ? '正在后台建立动漫硬链接…可关闭窗口，任务会继续运行。'
          : '正在后台解压漫画…（首次漫画页数较多时可能较久，可关闭窗口，任务会继续运行）';
      }
      if (finished.error) {
        throw new Error(finished.error.message || '整理失败');
      }
      await applyOrganizeResult(kind, finished.result || {});
    } catch (error) {
      if (request !== state.organizeRequest) return;
      els.organizeStatus.textContent = (error && error.message) || '整理失败';
      els.organizeStatus.classList.add('is-error');
    } finally {
      state.organizeBusy = false;
      els.organizePreview.disabled = false;
      els.organizeRun.disabled = !state.organizePreview || state.organizePreview.available === false;
    }
  }

  function openOrganizeDialog() {
    if (!els.organizeDialog || els.organizeDialog.open) return;
    state.organizeKind = 'anime';
    state.organizePreview = null;
    state.organizeRequest += 1;
    updateOrganizeTabs();
    els.organizeSummary.textContent = '点击“预览”查看将要新增或跳过的项目。';
    els.organizeList.replaceChildren();
    els.organizeStatus.textContent = '';
    els.organizeStatus.classList.remove('is-error');
    els.organizeRun.disabled = true;
    els.organizeDialog.showModal();
    syncBodyLock();
    void loadOrganizePreview();
  }

  function setOrganizeKind(kind) {
    if (!['anime', 'manga'].includes(kind) || kind === state.organizeKind || state.organizeBusy) return;
    state.organizeKind = kind;
    state.organizePreview = null;
    state.organizeRequest += 1;
    updateOrganizeTabs();
    els.organizeSummary.textContent = '点击“预览”查看将要新增或跳过的项目。';
    els.organizeList.replaceChildren();
    els.organizeStatus.textContent = '';
    els.organizeStatus.classList.remove('is-error');
    els.organizeRun.disabled = true;
    void loadOrganizePreview();
  }

  function closeOrganizeDialog({ restoreFocus = true } = {}) {
    if (!els.organizeDialog || !els.organizeDialog.open) return;
    state.organizeRequest += 1;
    state.organizePreview = null;
    els.organizeDialog.close();
    syncBodyLock();
    if (restoreFocus) {
      const trigger = els.organizeButton;
      if (trigger && trigger.isConnected) {
        window.requestAnimationFrame(() => trigger.focus({ preventScroll: true }));
      }
    }
  }

  function itemIsFinished(item) {
    const progress = item && item.progress;
    if (!progress) return false;
    if (progress.finished === true) return true;
    const duration = Number(progress.duration) || Number(((item.media || {}).duration) || 0);
    const position = Number(progress.position) || 0;
    if (!(duration > 0)) return false;
    return position / duration >= 0.95 || (duration > 10 && position >= duration - 5);
  }

  function itemResumeText(item) {
    const progress = item && item.progress;
    if (!progress) return '';
    const position = Number(progress.position) || 0;
    if (itemIsFinished(item)) return '已看完';
    if (position >= 3) return `看到 ${formatDuration(position)}`;
    return '';
  }

  function animeSeriesMap() {
    const groups = new Map();
    for (const item of state.items) {
      if (item.category !== '动漫') continue;
      const key = String(item.anime_series_key || '').trim();
      if (!key) continue;
      let group = groups.get(key);
      if (!group) {
        const title = String(item.anime_series_title || item.anime_series_path || '未分类').trim();
        group = { key, title: title || '未分类', episodes: [] };
        groups.set(key, group);
      }
      group.episodes.push(item);
    }
    for (const group of groups.values()) {
      group.episodes.sort((a, b) => {
        const ai = Number(a.anime_series_index) || 0;
        const bi = Number(b.anime_series_index) || 0;
        if (ai && bi && ai !== bi) return ai - bi;
        return state.titleCollator.compare(a.relative_path || a.filename || '', b.relative_path || b.filename || '');
      });
    }
    return groups;
  }

  function seriesWatchedCount(group) {
    return group.episodes.reduce((count, item) => count + (itemIsFinished(item) ? 1 : 0), 0);
  }

  function createSeriesCard(group) {
    const first = group.episodes[0];
    const total = group.episodes.length;
    const watched = seriesWatchedCount(group);
    const card = makeEl('div', 'media-card series-card');
    card.dataset.seriesKey = group.key;
    card.setAttribute('aria-label', `打开电视剧 ${group.title}，共 ${total} 集，已看 ${watched} 集`);
    const hitbox = makeEl('button', 'card-hitbox');
    hitbox.type = 'button';
    hitbox.setAttribute('aria-label', `打开电视剧 ${group.title}`);
    card.appendChild(hitbox);
    const poster = makeEl('span', 'media-poster');
    const fallback = makeEl('span', 'poster-fallback');
    fillFallback(fallback, { id: group.key, title: group.title });
    poster.appendChild(fallback);
    if (first.poster_url) {
      const image = document.createElement('img');
      image.alt = '';
      image.loading = 'lazy';
      image.decoding = 'async';
      image.addEventListener('load', () => image.classList.add('is-loaded'), { once: true });
      image.addEventListener('error', () => image.remove(), { once: true });
      image.src = first.poster_url;
      poster.appendChild(image);
    }
    const badges = makeEl('span', 'poster-badges');
    badges.appendChild(makeEl('span', 'poster-badge accent', '电视剧'));
    badges.appendChild(makeEl('span', 'poster-badge', `${total} 集`));
    poster.appendChild(badges);
    const progress = makeEl('span', 'series-progress');
    const progressFill = makeEl('span', 'series-progress-fill');
    progressFill.style.width = `${total > 0 ? Math.round((watched / total) * 100) : 0}%`;
    progress.appendChild(progressFill);
    poster.appendChild(progress);
    card.appendChild(poster);
    const copy = makeEl('span', 'card-copy');
    const titleNode = makeEl('span', 'card-title');
    setTitleText(titleNode, group.title);
    copy.appendChild(titleNode);
    copy.appendChild(makeEl('span', 'card-meta', watched > 0
      ? `${total} 集 · 已看 ${watched} 集`
      : `${total} 集 · 电视剧`));
    card.appendChild(copy);
    const quickPlay = makeEl('button', 'series-quick-play');
    quickPlay.type = 'button';
    quickPlay.dataset.seriesPlay = 'true';
    quickPlay.setAttribute('aria-label', `从第 1 集播放 ${group.title}`);
    quickPlay.innerHTML = SVG.play;
    poster.appendChild(quickPlay);
    return card;
  }

  function playbackSpecFor(item) {
    return { mode: 'direct', quality: 'original' };
  }

  function closeSeriesDialog({ restoreFocus = true } = {}) {
    if (!els.seriesDialog || !els.seriesDialog.open) return;
    const trigger = state.seriesTrigger;
    state.seriesKey = null;
    state.seriesTrigger = null;
    els.seriesDialog.close();
    syncBodyLock();
    if (restoreFocus && trigger && trigger.isConnected) {
      window.requestAnimationFrame(() => trigger.focus({ preventScroll: true }));
    }
  }

  function openSeriesView(seriesKey, trigger = null) {
    const group = animeSeriesMap().get(String(seriesKey));
    if (!group || group.episodes.length < 2) return;
    state.seriesKey = group.key;
    state.seriesTrigger = trigger || document.activeElement;
    const total = group.episodes.length;
    const watched = seriesWatchedCount(group);
    const finishedAll = total > 0 && watched >= total;
    setTitleText(els.seriesTitle, group.title, { eager: true });
    els.seriesMeta.textContent = finishedAll ? `共 ${total} 集 · 已全部看完` : `共 ${total} 集 · 已看 ${watched} 集`;
    els.seriesProgress.textContent = `${watched} / ${total} 集`;
    els.seriesPlayAll.textContent = finishedAll ? '重新从第 1 集播放' : '从第 1 集开始播放';
    const fragment = document.createDocumentFragment();
    group.episodes.forEach((item, index) => {
      fragment.appendChild(createSeriesEpisodeRow(item, index));
    });
    els.seriesEpisodes.replaceChildren(fragment);
    if (!els.seriesDialog.open) els.seriesDialog.showModal();
    syncBodyLock();
    refreshTitleObserver();
  }

  function createSeriesEpisodeRow(item, index) {
    const finished = itemIsFinished(item);
    const row = makeEl('div', `series-episode${finished ? ' is-finished' : ''}`);
    const play = makeEl('button', 'series-episode-play');
    play.type = 'button';
    play.dataset.itemId = item.id;
    const number = Number(item.anime_series_index) || index + 1;
    play.appendChild(makeEl('span', 'series-episode-index', String(number).padStart(2, '0')));
    const copy = makeEl('span', 'series-episode-copy');
    const titleNode = makeEl('span', 'series-episode-title');
    setTitleText(titleNode, item.title || item.filename || `第 ${number} 集`);
    copy.appendChild(titleNode);
    const metaParts = [];
    const duration = Number((item.media || {}).duration) || 0;
    if (duration > 0) metaParts.push(formatDuration(duration));
    const resumed = itemResumeText(item);
    if (resumed) metaParts.push(resumed);
    copy.appendChild(makeEl('span', 'series-episode-meta', metaParts.join(' · ') || `第 ${number} 集`));
    play.appendChild(copy);
    if (finished) play.appendChild(makeEl('span', 'series-episode-check', '✓'));
    const detail = makeEl('button', 'series-episode-detail', '详情');
    detail.type = 'button';
    detail.dataset.itemId = item.id;
    row.append(play, detail);
    return row;
  }

  function startSeriesPlayback(seriesKey, startIndex = 0) {
    const group = animeSeriesMap().get(String(seriesKey));
    if (!group || group.episodes.length === 0) return;
    const index = Math.min(Math.max(0, Number(startIndex) || 0), group.episodes.length - 1);
    const item = group.episodes[index];
    const spec = playbackSpecFor(item);
    const queue = { items: group.episodes, index, key: group.key };
    closeSeriesDialog({ restoreFocus: false });
    openPlayer(item, spec.mode, spec.quality, 0, queue);
  }

  function render() {
    updateMediaSwitch();
    if (isMangaMode()) {
      renderManga();
      renderSummary();
      updateScanUI();
      refreshTitleObserver();
      return;
    }
    const filtered = getFilteredItems();
    state.filtered = filtered;
    const sourceCount = categoryItems().length;
    const showSkeleton = state.loading && state.items.length === 0;
    const showEmpty = !state.loading && sourceCount === 0;
    const showNoResults = !state.loading && sourceCount > 0 && filtered.length === 0;

    els.skeletonGrid.hidden = !showSkeleton;
    els.emptyState.hidden = !showEmpty;
    els.noResults.hidden = !showNoResults;
    els.mediaGrid.hidden = showSkeleton || showEmpty || showNoResults;

    if (showSkeleton || showEmpty || showNoResults) {
      clearNode(els.mediaGrid);
      state.mediaPage = 1;
      state.mediaPageCount = 1;
      renderPagination(
        els.mediaPagination, els.mediaPrev, els.mediaPageInfo, els.mediaNext, 1, 1
      );
    } else {
      const entries = mediaGridEntries(filtered);
      const pageSize = pageSizeForGrid(els.mediaGrid);
      state.mediaPageSize = pageSize;
      const pageCount = Math.max(1, Math.ceil(entries.length / pageSize));
      state.mediaPageCount = pageCount;
      state.mediaPage = clampPage(state.mediaPage, pageCount);
      const start = (state.mediaPage - 1) * pageSize;
      const pageEntries = entries.slice(start, start + pageSize);
      const fragment = document.createDocumentFragment();
      for (const entry of pageEntries) {
        if (entry.kind === 'series') fragment.appendChild(createSeriesCard(entry.group));
        else fragment.appendChild(createCard(entry.item));
      }
      els.mediaGrid.replaceChildren(fragment);
      renderPagination(
        els.mediaPagination, els.mediaPrev, els.mediaPageInfo, els.mediaNext,
        state.mediaPage, pageCount
      );
    }
    if (showEmpty) {
      els.emptyStatusBtn.textContent = state.status && state.status.gpu && !state.status.gpu.available
        ? '查看 GPU 权限与运行状态'
        : '查看运行状态';
    }
    renderSummary();
    updateScanUI();
    refreshTitleObserver();
  }

  function hashHue(text) {
    let hash = 0;
    for (let index = 0; index < text.length; index += 1) {
      hash = ((hash * 31) + text.charCodeAt(index)) >>> 0;
    }
    return hash % 360;
  }

  function firstVisibleChar(title) {
    const cleaned = String(title || '').trim().replace(/^[\s"'“”‘’《》〈〉【】\[\]()（）{}·.,，。:：;；\-_—]+/, '');
    if (!cleaned) return '影';
    return Array.from(cleaned)[0] || '影';
  }

  function fillFallback(container, item) {
    clearNode(container);
    container.style.setProperty('--hue', String(hashHue(item.id || item.title || '')));
    container.appendChild(makeEl('span', 'fallback-mark', 'L-VIDEO'));
    container.appendChild(makeEl('span', 'fallback-letter', firstVisibleChar(item.title)));
    container.appendChild(makeEl('span', 'fallback-label', 'NO POSTER'));
  }

  function videoDisplaySize(video) {
    if (!video) return { width: 0, height: 0 };
    return {
      width: Number(video.display_width) || Number(video.width) || 0,
      height: Number(video.display_height) || Number(video.height) || 0,
    };
  }

  function resolutionLabel(video) {
    if (!video) return '';
    const { width, height } = videoDisplaySize(video);
    if (!width && !height) return '';
    if (width >= 3800 || height >= 2140) return '4K';
    if (width >= 2500 || height >= 1400) return '2K';
    if (width >= 1900 || height >= 1060) return '1080P';
    if (width >= 1260 || height >= 700) return '720P';
    if (width >= 840 || height >= 470) return '480P';
    return `${height}P`;
  }

  function hdrShort(hdr) {
    if (!hdr) return '';
    if (/dolby/i.test(hdr)) return 'DV';
    if (/hdr10\+/i.test(hdr)) return 'HDR10+';
    if (/hdr/i.test(hdr)) return 'HDR';
    if (/hlg/i.test(hdr)) return 'HLG';
    return hdr;
  }

  function codecLabel(codec) {
    if (!codec) return '未知';
    return CODEC_LABELS[String(codec).toLowerCase()] || String(codec).toUpperCase();
  }

  function audioLabel(codec) {
    if (!codec) return '未知';
    return AUDIO_LABELS[String(codec).toLowerCase()] || String(codec).toUpperCase();
  }

  function formatDuration(seconds) {
    const total = Math.round(Number(seconds) || 0);
    if (total <= 0) return '';
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const secs = total % 60;
    if (hours > 0) {
      return minutes > 0 ? `${hours} 小时 ${minutes} 分` : `${hours} 小时`;
    }
    if (minutes > 0) {
      return `${minutes} 分钟`;
    }
    return `${secs} 秒`;
  }

  function formatBytes(bytes) {
    const value = Number(bytes) || 0;
    if (value <= 0) return '';
    const units = ['B', 'KB', 'MB', 'GB', 'TB'];
    let index = 0;
    let current = value;
    while (current >= 1024 && index < units.length - 1) {
      current /= 1024;
      index += 1;
    }
    const precision = index === 0 ? 0 : current >= 100 ? 0 : current >= 10 ? 1 : 2;
    return `${current.toFixed(precision)} ${units[index]}`;
  }

  function formatBitrate(value) {
    const number = Number(value) || 0;
    if (number <= 0) return '';
    if (number >= 1000000) return `${(number / 1000000).toFixed(1)} Mbps`;
    return `${Math.round(number / 1000)} kbps`;
  }

  function channelsLabel(audio) {
    if (!audio) return '';
    const channels = Number(audio.channels) || 0;
    if (channels === 1) return '1.0';
    if (channels === 2) return '2.0';
    if (channels === 6) return '5.1';
    if (channels === 8) return '7.1';
    if (channels > 0) return `${channels} 声道`;
    return audio.channel_layout || '';
  }

  function createCard(item) {
    const card = makeEl('div', `media-card${item.playable ? '' : ' is-unavailable'}`);
    card.dataset.id = item.id;

    const hitbox = makeEl('button', 'card-hitbox');
    hitbox.type = 'button';
    hitbox.setAttribute('aria-label', `播放 ${cardAriaLabel(item)}`);
    card.appendChild(hitbox);

    const poster = makeEl('span', 'media-poster');
    const fallback = makeEl('span', 'poster-fallback');
    fillFallback(fallback, item);
    poster.appendChild(fallback);
    if (item.poster_url) {
      const image = document.createElement('img');
      image.alt = '';
      image.loading = 'lazy';
      image.decoding = 'async';
      image.addEventListener('load', () => image.classList.add('is-loaded'), { once: true });
      image.addEventListener('error', () => image.remove(), { once: true });
      image.src = item.poster_url;
      poster.appendChild(image);
    }

    const badges = makeEl('span', 'poster-badges');
    if (!item.playable) {
      badges.appendChild(makeEl('span', 'poster-badge danger', '无法识别'));
    } else if (item.media && item.media.video) {
      const quality = resolutionLabel(item.media.video);
      if (quality) badges.appendChild(makeEl('span', 'poster-badge', quality));
      const hdr = hdrShort(item.media.video.hdr);
      if (hdr) badges.appendChild(makeEl('span', 'poster-badge accent', hdr));
    }
    if (badges.childElementCount > 0) poster.appendChild(badges);

    if (item.hardlinked) {
      const mark = makeEl('span', 'hardlink-mark');
      mark.title = `硬链接文件 · 链接数 ${item.link_count || 2}`;
      const icon = document.createElement('span');
      icon.innerHTML = SVG.link;
      mark.appendChild(icon.firstElementChild || icon);
      poster.appendChild(mark);
    }

    const play = makeEl('span', 'card-play');
    play.title = '直接播放';
    const playIcon = document.createElement('span');
    playIcon.innerHTML = SVG.play;
    play.appendChild(playIcon.firstElementChild || playIcon);
    poster.appendChild(play);

    const container = item.media && item.media.container;
    if (container) {
      poster.appendChild(makeEl('span', 'poster-format', container));
    }

    const menu = makeEl('button', 'card-menu-trigger');
    menu.type = 'button';
    menu.title = '更多操作';
    menu.setAttribute('aria-label', `更多操作：${item.title || item.filename}`);
    menu.setAttribute('aria-haspopup', 'menu');
    menu.setAttribute('aria-controls', 'cardMenu');
    menu.setAttribute('aria-expanded', 'false');
    const menuIcon = document.createElement('span');
    menuIcon.innerHTML = SVG.more;
    menu.appendChild(menuIcon.firstElementChild || menuIcon);
    poster.appendChild(menu);

    const copy = makeEl('span', 'card-copy');
    const titleNode = makeEl('span', 'card-title');
    setTitleText(titleNode, item.title || item.filename);
    copy.appendChild(titleNode);
    const meta = makeEl('span', 'card-meta');
    appendMetaParts(meta, item);
    copy.appendChild(meta);
    card.appendChild(poster);
    card.appendChild(copy);
    return card;
  }

  function cardAriaLabel(item) {
    const parts = [item.title || item.filename];
    if (item.series_title && item.series_title !== item.title) parts.push(item.series_title);
    if (item.episode_code) parts.push(item.episode_code);
    if (item.year) parts.push(String(item.year));
    const duration = formatDuration(item.media && item.media.duration);
    if (duration) parts.push(duration);
    if (item.hardlinked) parts.push('硬链接文件');
    if (!item.playable) parts.push('格式无法识别');
    return parts.join('，');
  }

  function defaultTranscodeQuality(item) {
    const video = (item.media && item.media.video) || {};
    const { height } = videoDisplaySize(video);
    if (height >= 1080) return '1080';
    if (height >= 720) return '720';
    return '480';
  }

  async function playItemDirect(item) {
    if (!item) return;
    if (!item.playable) {
      showToast('该文件无法识别视频流');
      return;
    }
    // 默认先尝试原始文件直连；浏览器不支持该封装/编码时，播放器会自动改成转码。
    const quality = 'original';
    const mode = 'direct';
    const start = await resumeStartFor(item);
    if (!findItem(item.id)) return;
    openPlayer(item, mode, quality, start);
  }

  function handleCardClick(event) {
    const quickPlay = event.target.closest('[data-series-play]');
    if (quickPlay) {
      event.preventDefault();
      const owner = quickPlay.closest('.series-card[data-series-key]');
      if (owner) startSeriesPlayback(owner.dataset.seriesKey, 0);
      return;
    }
    const seriesCard = event.target.closest('.series-card[data-series-key]');
    if (seriesCard) {
      event.preventDefault();
      openSeriesView(seriesCard.dataset.seriesKey, seriesCard);
      return;
    }
    const card = event.target.closest('.media-card');
    if (!card) return;
    const item = findItem(card.dataset.id);
    if (!item) {
      showToast('媒体项已不存在');
      return;
    }
    const menuTrigger = event.target.closest('.card-menu-trigger');
    if (menuTrigger) {
      event.preventDefault();
      event.stopPropagation();
      toggleCardMenu(item, menuTrigger);
      return;
    }
    event.preventDefault();
    playItemDirect(item);
  }

  function positionCardMenu() {
    if (!state.cardMenu) return;
    const trigger = state.cardMenu.trigger;
    if (!trigger || !trigger.isConnected) {
      closeCardMenu({ restoreFocus: false });
      return;
    }
    const anchor = trigger.getBoundingClientRect();
    if (
      anchor.bottom < 0
      || anchor.top > window.innerHeight
      || anchor.right < 0
      || anchor.left > window.innerWidth
    ) {
      closeCardMenu({ restoreFocus: false });
      return;
    }
    const box = els.cardMenu.getBoundingClientRect();
    const gap = 8;
    const margin = 10;
    let left = anchor.right - box.width;
    left = Math.min(
      Math.max(left, margin),
      Math.max(margin, window.innerWidth - box.width - margin)
    );
    let top = anchor.bottom + gap;
    if (top + box.height > window.innerHeight - margin) {
      top = anchor.top - box.height - gap;
    }
    top = Math.min(
      Math.max(top, margin),
      Math.max(margin, window.innerHeight - box.height - margin)
    );
    els.cardMenu.style.left = `${Math.round(left)}px`;
    els.cardMenu.style.top = `${Math.round(top)}px`;
  }

  function openCardMenu(item, trigger) {
    if (!item || !trigger || !els.cardMenu) return;
    closeCardMenu({ restoreFocus: false });
    state.cardMenu = { item, trigger };
    els.cardMenu.hidden = false;
    els.cardMenu.style.visibility = 'hidden';
    trigger.setAttribute('aria-expanded', 'true');
    positionCardMenu();
    els.cardMenu.style.visibility = '';
    window.requestAnimationFrame(() => {
      if (!state.cardMenu) return;
      positionCardMenu();
      els.cardMenuPlay.focus({ preventScroll: true });
    });
  }

  function closeCardMenu({ restoreFocus = true } = {}) {
    if (!state.cardMenu) return;
    const trigger = state.cardMenu.trigger;
    state.cardMenu = null;
    els.cardMenu.hidden = true;
    if (trigger) trigger.setAttribute('aria-expanded', 'false');
    if (restoreFocus && trigger && trigger.isConnected) {
      trigger.focus({ preventScroll: true });
    }
  }

  function toggleCardMenu(item, trigger) {
    if (
      state.cardMenu
      && state.cardMenu.item.id === item.id
      && state.cardMenu.trigger === trigger
    ) {
      closeCardMenu();
      return;
    }
    openCardMenu(item, trigger);
  }

  function activateCardMenu(action) {
    const menu = state.cardMenu;
    if (!menu) return;
    const item = findItem(menu.item.id) || menu.item;
    const trigger = menu.trigger;
    closeCardMenu();
    if (action === 'play') {
      playItemDirect(item);
    } else if (action === 'detail') {
      openDetail(item.id, trigger);
    } else if (action === 'delete') {
      openDeleteDialog(item);
    }
  }

  function openDeleteDialog(item) {
    if (!item || !els.deleteDialog || els.deleteDialog.open) return;
    closeCardMenu({ restoreFocus: false });
    state.deleteTarget = item;
    state.deleteBusy = false;
    state.deleteReturnFocus = document.activeElement;
    els.deleteDialogFile.textContent = item.relative_path || item.filename || '';
    const cascadeAvailable = Boolean(
      state.status && state.status.delete_source === true && item.hardlinked
    );
    els.deleteDialogCascadeWrap.hidden = !cascadeAvailable;
    els.deleteDialogCascade.checked = cascadeAvailable;
    els.deleteDialogError.hidden = true;
    els.deleteDialogError.textContent = '';
    syncDeleteDialogCopy(item);
    syncDeleteDialogButtons();
    els.deleteDialog.showModal();
    syncBodyLock();
    window.requestAnimationFrame(() => {
      if (els.deleteDialog.open) els.deleteCancel.focus({ preventScroll: true });
    });
  }

  function syncDeleteDialogCopy(item = state.deleteTarget) {
    if (!item) return;
    const cascade = Boolean(
      els.deleteDialogCascadeWrap
      && !els.deleteDialogCascadeWrap.hidden
      && els.deleteDialogCascade.checked
    );
    if (cascade) {
      els.deleteDialogNote.textContent = '将永久删除本地视频文件、对应的源文件，并从 Transmission / qBittorrent 移除对应种子任务（包含该种子中的其他文件）；此操作无法撤销。';
      els.deleteDialogHint.textContent = '只对硬链接媒体生效：源文件与当前视频通过 inode 校验，种子含多个大视频时会中止；Transmission 和 qBittorrent 都会被检查。';
      els.deleteDialogHint.hidden = false;
    } else {
      els.deleteDialogNote.textContent = '将永久删除本地视频文件，并清理因此变空的上级文件夹；同目录下的 NFO、海报、字幕等其他文件不会删除。此操作无法撤销。';
      els.deleteDialogHint.textContent = '这是一个硬链接。删除只移除当前库中的路径，MDC 源文件和其他硬链接不会删除。';
      els.deleteDialogHint.hidden = !item.hardlinked;
    }
  }

  function openDeleteForSelected() {
    const item = state.selectedId ? findItem(state.selectedId) : null;
    if (!item) {
      showToast('媒体项已不存在');
      return;
    }
    openDeleteDialog(item);
  }

  function syncDeleteDialogButtons() {
    if (!els.deleteDialog) return;
    const busy = state.deleteBusy;
    els.deleteCancel.disabled = busy;
    els.deleteConfirm.disabled = busy;
    els.deleteConfirm.textContent = busy ? '正在删除…' : '永久删除';
    els.deleteDialog.setAttribute('aria-busy', busy ? 'true' : 'false');
  }

  function closeDeleteDialog({ restoreFocus = true } = {}) {
    if (!els.deleteDialog || !els.deleteDialog.open) {
      state.deleteTarget = null;
      return;
    }
    const returnFocus = state.deleteReturnFocus;
    state.deleteTarget = null;
    state.deleteBusy = false;
    state.deleteReturnFocus = null;
    syncDeleteDialogButtons();
    els.deleteDialogError.hidden = true;
    els.deleteDialogError.textContent = '';
    els.deleteDialog.close();
    syncBodyLock();
    if (restoreFocus && returnFocus && returnFocus.isConnected) {
      window.requestAnimationFrame(() => returnFocus.focus({ preventScroll: true }));
    }
  }

  function focusAfterDelete() {
    const top = topView();
    if (top && top.type === 'category') {
      els.categorySheet.focus({ preventScroll: true });
      return;
    }
    if (top && top.type === 'detail') {
      els.detailSheet.focus({ preventScroll: true });
      return;
    }
    const firstCard = els.mediaGrid.querySelector('.media-card');
    if (firstCard) firstCard.focus({ preventScroll: true });
    else els.refreshBtn.focus({ preventScroll: true });
  }

  async function confirmDelete() {
    const target = state.deleteTarget;
    if (!target || state.deleteBusy) return;
    state.deleteBusy = true;
    els.deleteDialogError.hidden = true;
    els.deleteDialogError.textContent = '';
    syncDeleteDialogButtons();
    try {
      const cascade = Boolean(
        els.deleteDialogCascadeWrap
        && !els.deleteDialogCascadeWrap.hidden
        && els.deleteDialogCascade.checked
      );
      const result = await api(`/api/item/${target.id}/delete`, {
        method: 'POST',
        body: { confirm: true, delete_source: cascade },
        timeoutMs: 300000,
      });
      closeDeleteDialog({ restoreFocus: false });
      if (result && result.library) {
        applyScanPayload(result.library);
      } else {
        await manualRefresh();
      }
      const removed = result && Array.isArray(result.removed_folders) ? result.removed_folders.length : 0;
      let message = result && result.deleted
        ? (target.hardlinked ? '已移除当前库中的硬链接' : '已删除本地视频文件')
        : '本地视频文件已不存在';
      if (result && result.source_deleted) {
        const torrents = Array.isArray(result.torrent_removed) ? result.torrent_removed : [];
        message += torrents.length
          ? `；已删除源文件并从下载器移除 ${torrents.length} 个种子`
          : '；已删除源文件';
      }
      if (result && Array.isArray(result.cleanup_errors) && result.cleanup_errors.length) {
        message += '；部分空文件夹未能清理';
      } else if (removed > 0) {
        message += `，并清理 ${removed} 个空文件夹`;
      }
      showToast(message);
      window.requestAnimationFrame(focusAfterDelete);
    } catch (error) {
      state.deleteBusy = false;
      syncDeleteDialogButtons();
      els.deleteDialogError.textContent = error.message || '删除失败';
      els.deleteDialogError.hidden = false;
      window.requestAnimationFrame(() => {
        if (els.deleteDialog.open) els.deleteCancel.focus({ preventScroll: true });
      });
    }
  }

  // ---- 设置 ----

  async function openSettings(trigger) {
    if (!els.settingsDialog || els.settingsDialog.open) return;
    state.settingsReturnFocus = trigger || document.activeElement;
    try {
      const settings = await api('/api/settings', { timeoutMs: 10000 });
      state.settingsLoaded = true;
      renderSettings(settings);
      clearSettingsTest();
      setSettingsError('');
      setSettingsStatus('');
      els.settingsDialog.showModal();
      syncBodyLock();
      window.requestAnimationFrame(() => {
        if (els.settingsDialog.open) els.settingsClose.focus({ preventScroll: true });
      });
    } catch (error) {
      showToast((error && error.message) || '读取设置失败', 5000);
    }
  }

  function closeSettings(force = false) {
    if (!els.settingsDialog || !els.settingsDialog.open) return;
    if (!force && state.settingsDirty) {
      if (!window.confirm('有未保存的设置，确定关闭？')) return;
    }
    state.settingsDirty = false;
    els.settingsDialog.close();
  }

  function renderSettings(settings) {
    const value = settings || {};
    state.settings = value;
    els.settingsDeleteSource.checked = Boolean(value.delete_source);
    const transmission = value.transmission || {};
    const qbittorrent = value.qbittorrent || {};
    const mdc = value.mdc || {};
    els.settingsTrUrl.value = transmission.url || '';
    els.settingsTrUser.value = transmission.username || '';
    els.settingsTrPass.value = '';
    els.settingsTrPass.placeholder = transmission.password_set ? '已保存；留空不修改' : '未设置';
    els.settingsTrClearWrap.hidden = !transmission.password_set;
    els.settingsTrClear.checked = false;
    els.settingsQbUrl.value = qbittorrent.url || '';
    els.settingsQbUser.value = qbittorrent.username || '';
    els.settingsQbPass.value = '';
    els.settingsQbPass.placeholder = qbittorrent.password_set ? '已保存；留空不修改' : '未设置';
    els.settingsQbClearWrap.hidden = !qbittorrent.password_set;
    els.settingsQbClear.checked = false;
    els.settingsMdcUrl.value = mdc.url || '';
    els.settingsMdcUser.value = mdc.username || '';
    els.settingsMdcPass.value = '';
    els.settingsMdcPass.placeholder = mdc.password_set ? '已保存；留空不修改' : '未设置';
    els.settingsMdcClearWrap.hidden = !mdc.password_set;
    els.settingsMdcClear.checked = false;
    const source = value.source || {};
    els.settingsSourceInfo.textContent = source.available
      ? `源目录 ${source.mount || '/source'} 已只读挂载，可用于校验硬链接 inode。`
      : `警告：源目录 ${source.mount || '/source'} 未挂载；请更新 docker-compose.yml 并重建 L-VIDEO，否则只能测试连接，无法验证硬链接关系。`;
    els.settingsSourceInfo.classList.toggle('is-warning', !source.available);
    state.settingsDirty = false;
    clearSettingsTest();
  }

  function setSettingsError(message) {
    if (!els.settingsError) return;
    els.settingsError.textContent = message || '';
    els.settingsError.hidden = !message;
  }

  function setSettingsStatus(message) {
    if (!els.settingsStatus) return;
    els.settingsStatus.textContent = message || '';
    els.settingsStatus.hidden = !message;
  }

  function clearSettingsTest() {
    if (!els.settingsTestSection) return;
    els.settingsTestSection.hidden = true;
    els.settingsTestSummary.textContent = '';
    els.settingsTestTableWrap.hidden = true;
    els.settingsTestTable.hidden = true;
    els.settingsTestEmpty.hidden = true;
    clearNode(els.settingsTestTableBody);
  }

  function onSettingsEdited() {
    if (!els.settingsDialog || !els.settingsDialog.open) return;
    state.settingsDirty = true;
    clearSettingsTest();
    setSettingsError('');
    setSettingsStatus('');
  }

  function settingsPayload() {
    return {
      delete_source: Boolean(els.settingsDeleteSource.checked),
      transmission: {
        url: els.settingsTrUrl.value.trim(),
        username: els.settingsTrUser.value.trim(),
        password: els.settingsTrPass.value,
        clear_password: Boolean(els.settingsTrClear.checked),
      },
      qbittorrent: {
        url: els.settingsQbUrl.value.trim(),
        username: els.settingsQbUser.value.trim(),
        password: els.settingsQbPass.value,
        clear_password: Boolean(els.settingsQbClear.checked),
      },
      mdc: {
        url: els.settingsMdcUrl.value.trim(),
        username: els.settingsMdcUser.value.trim(),
        password: els.settingsMdcPass.value,
        clear_password: Boolean(els.settingsMdcClear.checked),
      },
    };
  }

  function updateSettingsControls() {
    const busy = state.settingsBusy || Boolean(state.settingsTesting) || Boolean(state.settingsDiscovering);
    const testButtons = [
      ['settingsTestTr', 'transmission', '测试访问'],
      ['settingsTestQb', 'qbittorrent', '测试访问'],
      ['settingsTestMdc', 'mdc', '测试 MDC 登录'],
    ];
    const autoButtons = [
      ['settingsAutoTr', 'transmission'],
      ['settingsAutoQb', 'qbittorrent'],
      ['settingsAutoMdc', 'mdc'],
    ];
    if (els.settingsSave) els.settingsSave.disabled = busy;
    for (const [id, manager, idleLabel] of testButtons) {
      const button = els[id];
      if (!button) continue;
      button.disabled = busy;
      button.textContent = state.settingsTesting === manager ? '测试中…' : idleLabel;
    }
    for (const [id, manager] of autoButtons) {
      const button = els[id];
      if (!button) continue;
      button.disabled = busy;
      button.textContent = state.settingsDiscovering === manager ? '识别中…' : '自动识别';
    }
  }

  function settingsUrlInput(manager) {
    if (manager === 'transmission') return els.settingsTrUrl;
    if (manager === 'qbittorrent') return els.settingsQbUrl;
    if (manager === 'mdc') return els.settingsMdcUrl;
    return null;
  }

  function isConnectionFailure(message) {
    return /无法连接|Name or service not known|Temporary failure in name resolution|Connection refused|timed out|连接超时|请求超时/i.test(String(message || ''));
  }

  async function discoverAddress(manager) {
    const response = await api('/api/settings/discover', {
      method: 'POST',
      body: { manager, lan_host: window.location.hostname },
      timeoutMs: 120000,
    });
    const result = response && response.result;
    if (!result || result.found !== true) return result || { manager, found: false, message: '未自动识别到可用地址' };
    const input = settingsUrlInput(manager);
    if (input) input.value = result.url;
    state.settingsDirty = true;
    return result;
  }

  async function runAutoDetect(manager) {
    if (!els.settingsDialog || state.settingsBusy || state.settingsTesting || state.settingsDiscovering) return;
    if (state.settingsDirty) {
      const saved = await saveSettings({ silent: true });
      if (!saved) return;
    }
    state.settingsDiscovering = manager;
    updateSettingsControls();
    setSettingsError('');
    setSettingsStatus('正在自动识别地址…');
    try {
      const result = await discoverAddress(manager);
      if (!result || result.found !== true) {
        renderSettingsTestError(manager, (result && result.message) || '未自动识别到可用地址');
        setSettingsStatus('');
        return;
      }
      if (!(await saveSettings({ silent: true }))) return;
      setSettingsStatus(`已识别地址：${result.url}，正在测试…`);
      state.settingsDiscovering = null;
      updateSettingsControls();
      await runSettingsTest(manager);
    } catch (error) {
      renderSettingsTestError(manager, (error && error.message) || '自动识别失败');
      setSettingsStatus('');
    } finally {
      state.settingsDiscovering = null;
      updateSettingsControls();
    }
  }

  async function saveSettings({ silent = false } = {}) {
    if (state.settingsBusy) return false;
    state.settingsBusy = true;
    updateSettingsControls();
    setSettingsError('');
    try {
      const response = await api('/api/settings', {
        method: 'POST',
        body: settingsPayload(),
        timeoutMs: 30000,
      });
      if (!response || !response.settings) throw new Error('服务器没有返回设置');
      renderSettings(response.settings);
      await loadStatus({ silent: true });
      if (!silent) setSettingsStatus('设置已保存');
      return true;
    } catch (error) {
      setSettingsError((error && error.message) || '保存设置失败');
      return false;
    } finally {
      state.settingsBusy = false;
      updateSettingsControls();
    }
  }

  function formatSettingsTestSummary(result) {
    let summary = `${result.torrent_count || 0} 个种子，${result.file_count || 0} 个文件；库内硬链接 ${result.library_hardlink_count || 0} 个，同 inode 匹配 ${result.matched_library_count || 0} 个`;
    if ((result.matched_hardlinks || 0) > (result.matched_library_count || 0)) {
      summary += `（${result.matched_hardlinks} 条种子文件记录）`;
    }
    if (result.size_only_matches) {
      summary += `；仅大小相同 ${result.size_only_matches} 条（不是硬链接，不会联动删除）`;
    }
    if (!result.mapping_available && result.mapping_error) {
      summary += `；${result.mapping_error}`;
    }
    return summary;
  }

  function renderSettingsTestError(manager, message) {
    const labels = { transmission: 'Transmission', qbittorrent: 'qBittorrent', mdc: 'MDC' };
    els.settingsTestSection.hidden = false;
    els.settingsTestTitle.textContent = `${labels[manager] || manager} · 访问失败`;
    els.settingsTestSummary.textContent = message || '访问失败';
    els.settingsTestTableWrap.hidden = true;
    els.settingsTestTable.hidden = true;
    els.settingsTestEmpty.hidden = true;
    clearNode(els.settingsTestTableBody);
  }

  function renderDownloaderTestResult(result) {
    els.settingsTestSection.hidden = false;
    els.settingsTestTitle.textContent = `${result.manager} · 访问成功`;
    els.settingsTestSummary.textContent = formatSettingsTestSummary(result);
    clearNode(els.settingsTestTableBody);
    const rows = Array.isArray(result.links) ? result.links : [];
    els.settingsTestTableWrap.hidden = false;
    if (!result.mapping_available || rows.length === 0) {
      els.settingsTestTable.hidden = true;
      els.settingsTestEmpty.hidden = false;
      els.settingsTestEmpty.textContent = !result.mapping_available
        ? (result.mapping_error || '源目录不可用，无法查看映射。')
        : `连接正常，但没有找到与库内硬链接视频同大小的种子文件。当前有 ${result.library_hardlink_count || 0} 个库内硬链接视频。`;
      return;
    }
    els.settingsTestTable.hidden = false;
    els.settingsTestEmpty.hidden = true;
    for (const row of rows) {
      const tr = document.createElement('tr');
      tr.appendChild(makeEl('td', '', row.manager || ''));
      const torrentCell = makeEl('td', '', row.torrent_name || '');
      torrentCell.title = row.torrent_name || '';
      tr.appendChild(torrentCell);
      const fileCell = document.createElement('td');
      const fileCode = makeEl('code', '', row.file_name || '');
      fileCode.title = row.file_name || '';
      fileCell.appendChild(fileCode);
      tr.appendChild(fileCell);
      const sourceCell = document.createElement('td');
      const sourceCode = makeEl('code', '', row.source_path || '');
      sourceCode.title = row.source_path || '';
      sourceCell.appendChild(sourceCode);
      tr.appendChild(sourceCell);
      const libraryCell = document.createElement('td');
      libraryCell.appendChild(makeEl('span', 'path-label', row.library_title || row.library_filename || ''));
      libraryCell.appendChild(makeEl('span', 'path-sub', row.library_filename || row.library_path || ''));
      libraryCell.title = row.library_path || '';
      tr.appendChild(libraryCell);
      const relationCell = document.createElement('td');
      const relation = makeEl(
        'span',
        `settings-relation ${row.hardlink ? 'is-hardlink' : 'is-size-only'}`,
        row.hardlink ? '同 inode 硬链接' : '仅大小相同'
      );
      relation.title = `源 inode ${row.source_inode}，库 inode ${row.library_inode}；源链接数 ${row.source_links}，库链接数 ${row.library_links}`;
      relationCell.appendChild(relation);
      tr.appendChild(relationCell);
      tr.appendChild(makeEl('td', '', formatBytes(row.size || 0)));
      els.settingsTestTableBody.appendChild(tr);
    }
  }

  function renderMdcTestResult(result) {
    els.settingsTestSection.hidden = false;
    els.settingsTestTitle.textContent = 'MDC · 访问成功';
    els.settingsTestSummary.textContent = `${result.message || '登录成功'}${result.username ? `（${result.username}）` : ''}${result.url ? ` · ${result.url}` : ''}`;
    els.settingsTestTableWrap.hidden = true;
    els.settingsTestTable.hidden = true;
    els.settingsTestEmpty.hidden = true;
    clearNode(els.settingsTestTableBody);
  }

  async function runSettingsTest(manager) {
    if (!els.settingsDialog || state.settingsBusy || state.settingsTesting || state.settingsDiscovering) return;
    if (state.settingsDirty) {
      const saved = await saveSettings({ silent: true });
      if (!saved) return;
    }
    state.settingsTesting = manager;
    updateSettingsControls();
    setSettingsError('');
    setSettingsStatus('正在测试访问…');
    try {
      for (let attempt = 0; attempt < 2; attempt += 1) {
        try {
          const response = await api('/api/settings/test', {
            method: 'POST',
            body: { manager, lan_host: window.location.hostname },
            timeoutMs: 180000,
          });
          const result = response && response.result;
          if (!result) throw new Error('服务器没有返回测试结果');
          if (manager === 'mdc') renderMdcTestResult(result);
          else renderDownloaderTestResult(result);
          setSettingsStatus('');
          return;
        } catch (error) {
          let discovered = null;
          if (attempt === 0 && isConnectionFailure(error && error.message)) {
            setSettingsStatus('连接失败，正在自动识别地址…');
            try {
              discovered = await discoverAddress(manager);
            } catch (discoveryError) {
              discovered = { found: false, message: discoveryError.message || '自动识别失败' };
            }
            if (discovered && discovered.found === true) {
              if (!(await saveSettings({ silent: true }))) return;
              setSettingsStatus('已自动识别地址，正在重试…');
              continue;
            }
          }
          const suffix = discovered && discovered.found !== true && discovered.message
            ? `；${discovered.message}`
            : '';
          throw new Error(`${(error && error.message) || '测试失败'}${suffix}`);
        }
      }
    } catch (error) {
      renderSettingsTestError(manager, (error && error.message) || '测试失败');
      setSettingsStatus('');
    } finally {
      state.settingsTesting = null;
      updateSettingsControls();
    }
  }

  function appendMetaParts(parent, item) {
    const parts = [];
    if (item.series_title) {
      if (item.title !== item.series_title) {
        parts.push({ text: item.series_title, className: 'card-meta-series' });
      }
      if (item.episode_code) {
        parts.push({ text: item.episode_code });
      }
    }
    if (item.year && !item.series_title) parts.push({ text: String(item.year) });
    const duration = formatDuration(item.media && item.media.duration);
    if (duration) parts.push({ text: duration, className: 'card-meta-duration' });
    if (parts.length === 0) {
      parts.push({ text: item.media && item.media.unreadable ? '无法读取格式' : '本地视频' });
    }
    parts.forEach((part, index) => {
      if (index > 0) parent.appendChild(makeEl('span', 'card-meta-dot', '·'));
      const span = makeEl('span', part.className || '', part.text);
      if (part.className === 'card-meta-series') span.title = part.text;
      parent.appendChild(span);
    });
  }

  // ---- 详情 ----

  function findItem(itemId) {
    return state.items.find((item) => item.id === itemId) || null;
  }

  function openDetail(itemId, trigger) {
    const item = findItem(itemId);
    if (!item) {
      showToast('媒体项已不存在');
      return;
    }
    closeCardMenu({ restoreFocus: false });
    pushView({ type: 'detail', itemId }, trigger);
  }

  function openCategory(fact, trigger) {
    if (!fact || !fact.key) return;
    pushView({
      type: 'category',
      fact: {
        key: fact.key,
        value: fact.value,
        label: fact.label || fact.text || fact.value || '',
        text: fact.text || '',
      },
    }, trigger);
  }

  function topView() {
    return state.viewStack[state.viewStack.length - 1] || null;
  }

  function pushView(entry, trigger) {
    entry.trigger = trigger || document.activeElement;
    state.viewStack.push(entry);
    if (entry.type === 'detail') els.detailLayer.scrollTop = 0;
    if (entry.type === 'category') els.categoryBody.scrollTop = 0;
    showTopView({ focus: true });
  }

  function showTopView({ focus = false } = {}) {
    while (state.viewStack.length) {
      const top = topView();
      if (!top || top.type !== 'detail' || findItem(top.itemId)) break;
      state.viewStack.pop();
    }
    const top = topView();
    const detailOpen = Boolean(top && top.type === 'detail');
    const categoryOpen = Boolean(top && top.type === 'category');
    state.selectedId = detailOpen ? top.itemId : null;
    els.detailLayer.hidden = !detailOpen;
    els.categoryLayer.hidden = !categoryOpen;
    if (detailOpen) {
      const item = findItem(top.itemId);
      if (item) fillDetail(item);
      if (focus) {
        window.requestAnimationFrame(() => els.detailSheet.focus({ preventScroll: true }));
      }
    } else if (categoryOpen) {
      renderCategoryView(top);
      if (focus) {
        window.requestAnimationFrame(() => els.categorySheet.focus({ preventScroll: true }));
      }
    }
    syncBodyLock();
  }

  function popView({ restoreFocus = true } = {}) {
    if (!state.viewStack.length) return;
    const popped = state.viewStack.pop();
    const top = topView();
    showTopView({ focus: restoreFocus && Boolean(top) });
    if (restoreFocus && !top && popped.trigger && popped.trigger.isConnected) {
      window.requestAnimationFrame(() => popped.trigger.focus({ preventScroll: true }));
    }
  }

  function closeDetail({ restoreFocus = true } = {}) {
    const top = topView();
    if (!top || top.type !== 'detail') return;
    popView({ restoreFocus });
  }

  function renderCategoryView(entry) {
    const fact = entry.fact || {};
    const label = fact.label || fact.text || fact.value || '';
    els.categoryKicker.textContent = `分类 · ${FACT_CATEGORY_LABELS[fact.key] || '其他'}`;
    els.categoryTitle.textContent = label;
    const items = getCategoryItems(fact);
    els.categorySummary.textContent = `共 ${items.length} 个视频`;
    const hasItems = items.length > 0;
    els.categoryEmpty.hidden = hasItems;
    els.categoryGrid.hidden = !hasItems;
    if (!hasItems) {
      els.categoryGrid.replaceChildren();
      refreshTitleObserver();
      return;
    }
    const fragment = document.createDocumentFragment();
    for (const item of items) fragment.appendChild(createCard(item));
    els.categoryGrid.replaceChildren(fragment);
    refreshTitleObserver();
  }

  function fillDetail(item) {
    const media = item.media || {};
    const video = media.video;
    const isTv = Boolean(item.series_title || item.episode_code);
    let kicker = '电影';
    if (isTv) {
      if (item.series_title && item.series_title !== item.title) {
        kicker = item.episode_code
          ? `${item.series_title} · ${item.episode_code}`
          : item.series_title;
      } else {
        kicker = item.episode_code ? `剧集 · ${item.episode_code}` : '剧集';
      }
    }
    els.detailKicker.textContent = kicker;
    setTitleText(els.detailTitle, item.title || item.filename, { eager: true });
    const original = item.original_title && item.original_title !== item.title ? item.original_title : '';
    els.detailOriginal.textContent = original;
    els.detailOriginal.hidden = !original;

    renderDetailFacts(item);

    // 海报 / 氛围背景
    fillFallback(els.detailPosterFallback, item);
    const image = els.detailPoster;
    image.classList.remove('is-loaded');
    image.alt = `${item.title || item.filename} 海报`;
    image.onload = () => image.classList.add('is-loaded');
    image.onerror = () => {
      image.classList.remove('is-loaded');
      image.style.visibility = 'hidden';
    };
    if (item.poster_url) {
      image.style.visibility = 'visible';
      image.src = item.poster_url;
    } else {
      image.style.visibility = 'hidden';
      image.removeAttribute('src');
    }
    const backdrop = item.backdrop_url || item.poster_url;
    els.detailHeroBg.style.backgroundImage = backdrop ? `url("${backdrop}")` : 'none';

    els.detailOverview.textContent = item.overview || '';
    els.detailOverview.hidden = !item.overview;
    els.detailPath.textContent = item.path || '';
    renderDetailSpecs(item);
    updateDetailState(item);
  }

  function audioFactText(audio) {
    if (!audio) return '';
    const channels = channelsLabel(audio);
    return `${audioLabel(audio.codec)}${channels ? ` ${channels}` : ''}`;
  }

  function detailFactsFor(item) {
    const media = item.media || {};
    const video = media.video;
    const facts = [];
    if (item.year) {
      const year = String(item.year);
      facts.push({ text: year, key: 'year', value: year, label: year });
    }
    const duration = formatDuration(media.duration);
    if (duration) {
      facts.push({ text: duration, key: 'duration', value: duration, label: duration });
    }
    if (item.rating) {
      const rating = String(item.rating);
      facts.push({
        text: rating,
        icon: SVG.star,
        className: 'star',
        key: 'rating',
        value: rating,
        label: rating,
      });
    }
    if (video) {
      const resolution = resolutionLabel(video);
      const { width, height } = videoDisplaySize(video);
      if (resolution) {
        facts.push({
          text: `${resolution}${width && height ? ` · ${width}×${height}` : ''}`,
          key: 'resolution',
          value: resolution,
          label: resolution,
        });
      }
      if (video.hdr) {
        facts.push({ text: video.hdr, key: 'hdr', value: video.hdr, label: video.hdr });
      }
      facts.push({
        text: codecLabel(video.codec),
        key: 'codec',
        value: String(video.codec || '').toLowerCase(),
        label: codecLabel(video.codec),
      });
    }
    if (media.audio) {
      const audio = audioFactText(media.audio);
      facts.push({ text: audio, key: 'audio', value: audio, label: audio });
    }
    for (const genre of (item.genres || []).slice(0, 3)) {
      facts.push({ text: genre, key: 'genre', value: genre, label: genre });
    }
    return facts;
  }

  function itemMatchesCategory(item, fact) {
    const media = item.media || {};
    const video = media.video || {};
    const audio = media.audio || null;
    switch (fact.key) {
      case 'year':
        return item.year != null && String(item.year) === String(fact.value);
      case 'duration':
        return formatDuration(media.duration) === fact.value;
      case 'rating':
        return item.rating != null && String(item.rating) === String(fact.value);
      case 'resolution':
        return resolutionLabel(video) === fact.value;
      case 'hdr':
        return (video.hdr || '') === fact.value;
      case 'codec':
        return String(video.codec || '').toLowerCase() === String(fact.value).toLowerCase();
      case 'audio':
        return audioFactText(audio) === fact.value;
      case 'genre':
        return (item.genres || []).includes(fact.value);
      default:
        return false;
    }
  }

  function getCategoryItems(fact) {
    return sortLibraryItems(state.items.filter((item) => itemMatchesCategory(item, fact)));
  }

  function renderDetailFacts(item) {
    clearNode(els.detailFacts);
    let facts = detailFactsFor(item);
    if (!facts.length) {
      facts = [{ text: '暂无媒体信息' }];
    }
    for (const fact of facts) {
      const chip = makeEl(
        fact.key ? 'button' : 'span',
        `fact${fact.key ? ' fact-button' : ''}${fact.className ? ` ${fact.className}` : ''}`
      );
      if (fact.key) {
        chip.type = 'button';
        chip.title = '查看同类';
        chip.addEventListener('click', () => openCategory(fact, chip));
      }
      if (fact.icon) {
        const icon = document.createElement('span');
        icon.innerHTML = fact.icon;
        chip.appendChild(icon.firstElementChild || icon);
      }
      chip.appendChild(document.createTextNode(fact.text));
      els.detailFacts.appendChild(chip);
    }
  }

  function addSpec(label, value, wide = false) {
    if (!value) return;
    const wrapper = makeEl('div', `spec-item${wide ? ' spec-wide' : ''}`);
    wrapper.appendChild(makeEl('dt', '', label));
    wrapper.appendChild(makeEl('dd', '', value));
    els.detailSpecs.appendChild(wrapper);
  }

  function renderDetailSpecs(item) {
    clearNode(els.detailSpecs);
    const media = item.media || {};
    if (media.unreadable) {
      addSpec('状态', '无法读取视频格式');
      addSpec('错误信息', media.error || '未知错误', true);
      addSpec('文件大小', formatBytes(media.size || 0));
      addSpec('硬链接', item.hardlinked ? `是 · 链接数 ${item.link_count || 2}` : '否');
      addSpec('海报识别', item.poster_label || '未识别到');
      addSpec('识别来源', item.metadata_source === 'nfo' ? 'NFO + 文件名' : '文件名');
      return;
    }
    addSpec('封装', media.container || '未知', true);
    if (media.video) {
      const video = media.video;
      const bits = [];
      bits.push(codecLabel(video.codec));
      if (video.profile) bits.push(video.profile);
      const { width, height } = videoDisplaySize(video);
      if (width && height) bits.push(`${width}×${height}`);
      if (video.fps) bits.push(`${Number(video.fps).toFixed(video.fps === Math.round(video.fps) ? 0 : 2)} fps`);
      if (video.bit_depth) bits.push(`${video.bit_depth}-bit`);
      if (video.hdr) bits.push(video.hdr);
      addSpec('视频', bits.join(' · '), true);
    }
    if (media.audio) {
      const audio = media.audio;
      const bits = [audioLabel(audio.codec)];
      const channels = channelsLabel(audio);
      if (channels) bits.push(channels);
      const bitrate = formatBitrate(audio.bit_rate);
      if (bitrate) bits.push(bitrate);
      if (audio.language && audio.language !== 'und') bits.push(audio.language.toUpperCase());
      addSpec('音频', bits.join(' · '), true);
    } else {
      addSpec('音频', '无音轨');
    }
    if (media.duration) addSpec('时长', formatDuration(media.duration));
    const formatRate = formatBitrate(media.bit_rate);
    if (formatRate) addSpec('总码率', formatRate);
    addSpec('文件大小', formatBytes(media.size || 0));
    if (media.subtitle_count) addSpec('内封字幕', `${media.subtitle_count} 条`);
    addSpec('硬链接', item.hardlinked ? `是 · 链接数 ${item.link_count || 2}` : '否');
    addSpec('海报识别', item.poster_label || (item.poster_url ? '已识别' : '未识别到'));
    addSpec('识别来源', item.nfo_files && item.nfo_files.length
      ? `NFO（${item.nfo_files.join('、')}） + 文件名`
      : '文件名');
  }

  function updateDetailState(item) {
    const playable = Boolean(item.playable);
    els.playPrimary.disabled = !playable;
    els.playPrimaryText.textContent = '播放';
    els.playPrimaryIcon.innerHTML = SVG.play;
    els.qualityControl.hidden = !playable;
  }

  // ---- 运行状态 ----

  function openStatus(trigger) {
    state.statusReturnFocus = trigger || document.activeElement;
    renderStatus();
    els.statusLayer.hidden = false;
    syncBodyLock();
    void loadStatus({ silent: true });
    window.requestAnimationFrame(() => els.statusSheet.focus({ preventScroll: true }));
  }

  function closeStatus() {
    els.statusLayer.hidden = true;
    syncBodyLock();
    if (state.statusReturnFocus && state.statusReturnFocus.isConnected) {
      state.statusReturnFocus.focus({ preventScroll: true });
    }
    state.statusReturnFocus = null;
  }

  function statusSection(title) {
    const section = makeEl('section', 'status-section');
    section.appendChild(makeEl('h3', 'status-section-title', title));
    els.statusBody.appendChild(section);
    return section;
  }

  function statusRow(parent, label, value, useCode = false) {
    const row = makeEl('div', 'status-row');
    row.appendChild(makeEl('span', 'status-row-label', label));
    const valueNode = makeEl('span', 'status-row-value');
    if (useCode) valueNode.appendChild(makeEl('code', '', value));
    else valueNode.textContent = value;
    row.appendChild(valueNode);
    parent.appendChild(row);
  }

  function renderStatus() {
    clearNode(els.statusBody);
    const status = state.status;
    if (!status) {
      const section = statusSection('连接状态');
      statusRow(section, '状态', '暂时无法读取运行状态');
      return;
    }
    const scan = (state.library && state.library.scan) || status.scan || {};
    const roots = status.roots || [];
    const librarySection = statusSection('媒体目录');
    if (roots.length === 0) {
      statusRow(librarySection, '目录', '未配置');
    }
    for (const root of roots) {
      statusRow(librarySection, root.exists === false ? '目录不可用' : '监听目录', root.path || '—', true);
    }
    if (roots.length > 0) {
      const deletable = roots.every((root) => root.writable === true);
      statusRow(librarySection, '详情页删除', deletable ? '可用' : '不可用（媒体目录只读挂载）');
    }
    statusRow(
      librarySection,
      '文件监听',
      scan.watch_mode === 'polling' ? '备用轮询（inotify 不可用）' : 'inotify 实时监听'
    );
    statusRow(librarySection, '写入确认', '等待文件关闭 / 写入稳定后读取');
    statusRow(librarySection, '最近读取', scan.last_scan ? formatClock(scan.last_scan) : '—');
    if (scan.watch_error) statusRow(librarySection, '监听异常', scan.watch_error);
    if (scan.scan_error) statusRow(librarySection, '读取异常', scan.scan_error);

    const mangaAuto = status.manga_auto || {};
    if (mangaAuto.enabled) {
      const mangaAutoSection = statusSection('漫画自动入库');
      statusRow(mangaAutoSection, '状态', mangaAuto.running ? '后台监听中' : '已启用（未运行）');
      if (mangaAuto.source) statusRow(mangaAutoSection, '下载目录', mangaAuto.source, true);
      if (mangaAuto.target) statusRow(mangaAutoSection, '漫画库', mangaAuto.target, true);
      if (mangaAuto.available === false) {
        statusRow(mangaAutoSection, '目录状态', '下载目录或漫画库目录不可用');
      }
      statusRow(
        mangaAutoSection,
        '自动整理',
        `文件停止写入 ${Math.round(Number(mangaAuto.stable_seconds) || 0)} 秒后执行（每 ${Math.round(Number(mangaAuto.interval) || 0)} 秒检查）`
      );
      if (mangaAuto.last_run) statusRow(mangaAutoSection, '上次检查处理', formatClock(mangaAuto.last_run));
      if (mangaAuto.last_import) statusRow(mangaAutoSection, '上次入库', formatClock(mangaAuto.last_import));
      const autoResult = mangaAuto.last_result;
      if (autoResult) {
        statusRow(
          mangaAutoSection,
          '最近结果',
          `新增硬链接 ${autoResult.linked || 0}，解压 ${autoResult.extracted || 0} 页，跳过 ${autoResult.skipped || 0}，冲突 ${autoResult.conflicts || 0}，错误 ${autoResult.errors || 0}`
        );
        const samples = [
          ...(autoResult.error_samples || []),
          ...(autoResult.conflict_samples || []),
        ].slice(0, 3);
        if (samples.length) statusRow(mangaAutoSection, '最近异常', samples.join('；'), true);
      } else {
        statusRow(mangaAutoSection, '最近结果', '尚未自动整理，等待新漫画文件');
      }
      if (mangaAuto.last_error) statusRow(mangaAutoSection, '监听错误', mangaAuto.last_error);
    }

    const gpu = status.gpu || {};
    const gpuSection = statusSection('显卡解码');
    if (gpu.available && gpu.primary) {
      statusRow(gpuSection, '当前引擎', `${gpu.primary.decoder || gpu.primary.label}（自动模式优先）`);
    } else {
      statusRow(gpuSection, '当前引擎', 'GPU 硬解不可用，需要转码时回退 CPU 软件转码');
    }
    const candidates = gpu.candidates || [];
    if (candidates.length === 0) {
      const empty = makeEl('div', 'status-candidate-error', '未执行显卡检测');
      gpuSection.appendChild(empty);
    }
    for (const candidate of candidates) {
      const item = makeEl('div', 'status-candidate');
      const mark = makeEl('span', `status-mark ${candidate.ok ? 'ok' : 'fail'}`);
      const iconWrap = document.createElement('span');
      iconWrap.innerHTML = candidate.ok ? SVG.check : SVG.cross;
      mark.appendChild(iconWrap.firstElementChild || iconWrap);
      item.appendChild(mark);
      const copy = makeEl('div', 'status-candidate-copy');
      const name = makeEl('div', 'status-candidate-name');
      name.appendChild(makeEl('strong', '', candidate.label || candidate.id || '显卡'));
      name.appendChild(document.createTextNode(candidate.ok ? ' · 可用' : ' · 不可用'));
      copy.appendChild(name);
      if (!candidate.ok && candidate.error) {
        copy.appendChild(makeEl('div', 'status-candidate-error', candidate.error));
      }
      item.appendChild(copy);
      gpuSection.appendChild(item);
    }
    const hint = makeEl('div', 'status-hint');
    if (gpu.available) {
      const primary = gpu.primary || {};
      hint.textContent = `默认先由浏览器直连播放；需要转码时优先使用 ${primary.label || primary.decoder || '服务端 GPU'}，硬解启动失败时会自动回退 CPU 软件转码。直连由浏览器本机解码，不经过服务端 GPU。`;
    } else {
      hint.textContent = '没有检测到可用的 GPU 硬解。浏览器直连仍可正常播放；需要服务端转码时会自动回退 CPU 软件转码，首个分片可能较慢。NVIDIA 请检查驱动、容器运行时（gpus: all 或 FNOS 手动挂载）以及 /dev/nvidia*；Intel/AMD 请检查 /dev/dri 与 video、render 组权限。修改后重启容器，再刷新页面。';
    }
    gpuSection.appendChild(hint);

    const ffmpegSection = statusSection('FFmpeg');
    const ffmpeg = status.ffmpeg || {};
    statusRow(ffmpegSection, 'ffmpeg', ffmpeg.available ? `可用${ffmpeg.version ? ` · ${ffmpeg.version}` : ''}` : '不可用');
    if (ffmpeg.path) statusRow(ffmpegSection, '路径', ffmpeg.path, true);
    const ffprobe = status.ffprobe || {};
    statusRow(ffmpegSection, 'ffprobe', ffprobe.available ? '可用' : '不可用');
    const appSection = statusSection('应用');
    statusRow(appSection, '版本', `L-VIDEO v${status.version || '0.9.0'}`);
    statusRow(appSection, '说明', '扫描只读；可在详情页或卡片菜单手动删除本地视频文件并清理空文件夹');
  }

  // ---- 待确认删除 ----

  function updateLinkSyncBanner(summary) {
    const pending = Math.max(0, Number(summary && summary.pending) || 0);
    state.linkSyncSummary = { ...(summary || {}), pending };
    if (!els.linkSyncBanner) return;
    els.linkSyncBanner.hidden = pending <= 0;
    if (pending > 0) {
      els.linkSyncBannerTitle.textContent = `发现 ${pending} 项待确认的文件/种子缺失`;
      els.linkSyncBannerText.textContent = '点击查看种子、源文件和库内硬链接状态，再决定是否删除';
    }
  }

  async function loadLinkSyncSummary({ silent = true } = {}) {
    try {
      const data = await api('/api/link-sync/summary', { timeoutMs: 15000 });
      updateLinkSyncBanner(data);
    } catch (error) {
      if (!silent) showToast((error && error.message) || '读取待确认删除失败');
    }
  }

  function setLinkSyncStatus(message, isError = false) {
    if (!els.linkSyncStatus) return;
    els.linkSyncStatus.textContent = message || '';
    els.linkSyncStatus.classList.toggle('is-error', Boolean(isError));
  }

  function setLinkSyncActionsDisabled(disabled) {
    if (els.linkSyncRefresh) els.linkSyncRefresh.disabled = Boolean(disabled);
    if (els.linkSyncClose) els.linkSyncClose.disabled = Boolean(disabled);
    if (!els.linkSyncList) return;
    for (const button of els.linkSyncList.querySelectorAll('button')) {
      button.disabled = Boolean(disabled);
    }
  }

  function linkSyncPathStatusLabel(status) {
    if (status === 'ok') return '正常';
    if (status === 'missing') return '缺失';
    if (status === 'changed') return '已变化';
    return '未知';
  }

  function linkSyncTorrentStatusLabel(status) {
    if (status === 'present') return '存在';
    if (status === 'missing') return '缺失';
    return '未知';
  }

  function appendLinkSyncStatusGroup(parent, title, entries, kind) {
    if (!Array.isArray(entries) || entries.length === 0) return;
    const group = makeEl('div', 'link-sync-status-group');
    group.appendChild(makeEl('p', 'link-sync-status-title', title));
    for (const entry of entries) {
      const status = String((entry && entry.status) || 'unknown');
      const row = makeEl('div', `link-sync-status-row is-${status}`);
      const copy = makeEl('div', 'link-sync-status-copy');
      if (kind === 'torrent') {
        copy.appendChild(makeEl('span', 'link-sync-status-name', entry.name || entry.identity || '未命名种子'));
        const meta = [
          entry.manager,
          entry.hash ? `hash ${String(entry.hash).slice(0, 12)}` : '',
        ].filter(Boolean).join(' · ');
        copy.appendChild(makeEl('span', 'link-sync-path', meta));
      } else {
        copy.appendChild(makeEl('span', 'link-sync-status-name', entry.name || entry.path || '未命名文件'));
        copy.appendChild(makeEl('span', 'link-sync-path', entry.path || ''));
      }
      row.appendChild(copy);
      const label = kind === 'torrent'
        ? linkSyncTorrentStatusLabel(status)
        : linkSyncPathStatusLabel(status);
      row.appendChild(makeEl('span', `link-sync-state is-${status}`, label));
      group.appendChild(row);
    }
    parent.appendChild(group);
  }

  function renderLinkSyncDialog(data) {
    if (!els.linkSyncDialog) return;
    const items = Array.isArray(data.items) ? data.items : [];
    state.linkSyncPending = items;
    state.linkSyncTaskErrors = Array.isArray(data.task_errors)
      ? data.task_errors.filter(Boolean).map(String)
      : [];
    const pending = Math.max(0, Number(data.pending) || items.length);
    els.linkSyncSummary.textContent = pending > 0
      ? `共 ${pending} 项待确认`
      : '当前没有待确认项';
    if (els.linkSyncWarning) {
      if (state.linkSyncTaskErrors.length) {
        els.linkSyncWarning.hidden = false;
        els.linkSyncWarning.textContent = `部分下载器状态读取失败，请稍后刷新：${state.linkSyncTaskErrors.join('；')}`;
      } else {
        els.linkSyncWarning.hidden = true;
        els.linkSyncWarning.textContent = '';
      }
    }
    const fragment = document.createDocumentFragment();
    if (pending === 0) {
      fragment.appendChild(makeEl('div', 'link-sync-empty', '当前没有待处理的文件或种子缺失。'));
    }
    for (const item of items) {
      const card = makeEl('article', 'link-sync-item');
      const titleBox = makeEl('div', 'link-sync-item-titlebox');
      titleBox.appendChild(makeEl('h3', 'link-sync-item-title', item.title || item.key || '未命名文件'));
      const metaParts = [];
      if (item.pending_since) metaParts.push(`检测于 ${formatDateTime(item.pending_since)}`);
      if (item.size) metaParts.push(formatBytes(item.size));
      titleBox.appendChild(makeEl('p', 'link-sync-item-meta', metaParts.join(' · ') || '等待处理'));
      const badges = makeEl('div', 'link-sync-badges');
      if ((item.missing_sources || []).length) {
        badges.appendChild(makeEl('span', 'link-sync-badge', '源文件缺失'));
      }
      if ((item.missing_libraries || []).length) {
        badges.appendChild(makeEl('span', 'link-sync-badge', '库内硬链接缺失'));
      }
      if ((item.missing_torrents || []).length) {
        badges.appendChild(makeEl('span', 'link-sync-badge is-warn', '种子任务缺失'));
      }
      if ((item.changed_paths || []).length) {
        badges.appendChild(makeEl('span', 'link-sync-badge is-warn', '文件状态已变化'));
      }
      if (badges.childElementCount) titleBox.appendChild(badges);
      card.appendChild(titleBox);
      appendLinkSyncStatusGroup(card, '源文件', item.source_paths, 'path');
      appendLinkSyncStatusGroup(card, '库内硬链接', item.libraries, 'path');
      appendLinkSyncStatusGroup(card, '种子任务', item.torrents, 'torrent');
      const actions = makeEl('div', 'link-sync-actions');
      const keep = makeEl('button', 'btn btn-secondary', '保留文件');
      keep.type = 'button';
      keep.title = '保留源文件、库内硬链接和种子任务，并忽略本次缺失提醒';
      keep.addEventListener('click', () => void handleLinkSyncKeep(item));
      const remove = makeEl('button', 'btn btn-danger', '确认删除');
      remove.type = 'button';
      remove.addEventListener('click', () => void handleLinkSyncDelete(item));
      if (state.linkSyncBusyKey) {
        keep.disabled = true;
        remove.disabled = true;
      }
      actions.appendChild(keep);
      actions.appendChild(remove);
      card.appendChild(actions);
      fragment.appendChild(card);
    }
    els.linkSyncList.replaceChildren(fragment);
  }

  function openLinkSyncDialog(trigger) {
    if (!els.linkSyncDialog) return;
    state.linkSyncReturnFocus = trigger || document.activeElement;
    if (!els.linkSyncDialog.open) els.linkSyncDialog.showModal();
    syncBodyLock();
    setLinkSyncStatus('');
    void loadLinkSyncPending({ showLoading: true });
  }

  function closeLinkSyncDialog() {
    if (state.linkSyncBusyKey) return;
    if (!els.linkSyncDialog || !els.linkSyncDialog.open) return;
    els.linkSyncDialog.close();
  }

  async function loadLinkSyncPending({ showLoading = true } = {}) {
    if (!els.linkSyncDialog) return;
    const request = ++state.linkSyncRequest;
    if (showLoading) {
      els.linkSyncSummary.textContent = '正在检查下载器、源文件和库内硬链接状态…';
      els.linkSyncList.replaceChildren();
      if (els.linkSyncWarning) {
        els.linkSyncWarning.hidden = true;
        els.linkSyncWarning.textContent = '';
      }
      setLinkSyncStatus('');
    }
    els.linkSyncRefresh.disabled = true;
    try {
      const data = await api('/api/link-sync/pending', { timeoutMs: 180000 });
      if (request !== state.linkSyncRequest) return;
      renderLinkSyncDialog(data);
      updateLinkSyncBanner({ ...data, pending: data.pending || 0 });
      setLinkSyncStatus('');
    } catch (error) {
      if (request !== state.linkSyncRequest) return;
      els.linkSyncSummary.textContent = '读取失败';
      els.linkSyncList.replaceChildren();
      if (els.linkSyncWarning) els.linkSyncWarning.hidden = true;
      setLinkSyncStatus((error && error.message) || '读取失败', true);
    } finally {
      if (request === state.linkSyncRequest) els.linkSyncRefresh.disabled = false;
    }
  }

  async function runLinkSyncAction(kind, item) {
    const key = item && item.key;
    if (!key || state.linkSyncBusyKey) return;
    state.linkSyncBusyKey = key;
    setLinkSyncActionsDisabled(true);
    setLinkSyncStatus(kind === 'delete' ? '正在删除剩余文件和种子任务…' : '正在保留文件并忽略本次提醒…');
    let ok = false;
    let message = '';
    try {
      const data = await api(
        `/api/link-sync/${kind === 'delete' ? 'delete' : 'ignore'}`,
        {
          method: 'POST',
          body: kind === 'delete' ? { key, confirm: true } : { key },
          timeoutMs: 180000,
        }
      );
      ok = true;
      message = (data && data.message)
        || (kind === 'delete' ? '已确认删除' : '已保留文件');
    } catch (error) {
      message = (error && error.message) || '操作失败';
    }
    state.linkSyncBusyKey = null;
    if (!ok) {
      setLinkSyncActionsDisabled(false);
      setLinkSyncStatus(message, true);
      return;
    }
    state.linkSyncPending = state.linkSyncPending.filter((entry) => entry.key !== key);
    renderLinkSyncDialog({
      items: state.linkSyncPending,
      pending: state.linkSyncPending.length,
      task_errors: state.linkSyncTaskErrors,
    });
    updateLinkSyncBanner({ pending: state.linkSyncPending.length });
    setLinkSyncStatus(message);
    showToast(message, 3200);
    void loadLinkSyncSummary({ silent: true });
  }

  function handleLinkSyncDelete(item) {
    if (!item || !item.key || state.linkSyncBusyKey) return;
    const title = item.title || item.key || '该文件';
    const confirmed = window.confirm(
      `确认删除「${title}」剩余的源文件、库内硬链接和对应种子任务？\n\n此操作不可撤销。`
    );
    if (!confirmed) return;
    void runLinkSyncAction('delete', item);
  }

  function handleLinkSyncKeep(item) {
    if (!item || !item.key || state.linkSyncBusyKey) return;
    void runLinkSyncAction('ignore', item);
  }

  // ---- 播放器 ----

  function isIsoItem(item) {
    return Boolean(item && (item.iso || /\.iso$/i.test(item.filename || item.path || '')));
  }

  async function startPlaybackFromDetail() {
    if (!state.selectedId) return;
    const item = findItem(state.selectedId);
    if (!item || !item.playable) return;
    const quality = els.qualitySelect.value || 'original';
    const mode = quality === 'original' ? 'direct' : 'transcode';
    const start = await resumeStartFor(item);
    if (!findItem(item.id) || state.selectedId !== item.id) return;
    openPlayer(item, mode, quality, start);
  }

  function playerKickerFor(item) {
    if (item.series_title) {
      return item.episode_code
        ? `${item.series_title} · ${item.episode_code}`
        : item.series_title;
    }
    return '正在播放';
  }

  function initialPlayerCopy(item, mode) {
    const gpuOn = Boolean(state.status && state.status.gpu && state.status.gpu.available);
    if (mode === 'direct') {
      return { title: '正在打开原画…', subtitle: '由浏览器直接解码原始文件' };
    }
    if (mode === 'software') {
      return { title: '正在准备软件转码…', subtitle: 'CPU 正在生成首个 HLS 分片' };
    }
    if (gpuOn) {
      const primary = state.status.gpu.primary || {};
      return {
        title: '正在启动 GPU 硬解…',
        subtitle: `${primary.label || primary.decoder || '显卡'} 正在准备首个视频分片`,
      };
    }
    if (mode === 'auto' && item.direct_playable) {
      return { title: '正在打开原始文件…', subtitle: '当前没有可用 GPU，使用浏览器直接播放' };
    }
    if (mode === 'auto' || mode === 'transcode') {
      return { title: '正在准备软件转码…', subtitle: '当前没有可用 GPU，将使用 CPU 转码' };
    }
    return { title: '正在准备播放…', subtitle: '当前没有可用 GPU，将使用 CPU 转码' };
  }

  function setPlayerLoading(title, subtitle) {
    els.playerLoadingTitle.textContent = title;
    els.playerLoadingSub.textContent = subtitle || '';
  }

  function setPlayerBadges(badges) {
    clearNode(els.playerBadges);
    for (const badge of badges) {
      if (!badge || !badge.text) continue;
      const node = makeEl('span', `player-badge${badge.className ? ` ${badge.className}` : ''}`, badge.text);
      els.playerBadges.appendChild(node);
    }
    const info = makeEl('span', 'player-badge-info');
    info.innerHTML = SVG.info;
    els.playerBadges.appendChild(info);
  }

  function dimensionsLabel(value) {
    if (!value) return '';
    return String(value).replace('x', '×');
  }

  function badgeForMethod(method) {
    if (method === 'cuda') return 'NVIDIA 硬解';
    if (method === 'cuda_sw') return 'NVIDIA NVDEC';
    if (method === 'nvenc') return 'NVIDIA NVENC';
    if (method === 'vaapi') return 'VAAPI 硬解';
    if (method === 'qsv') return 'QSV 硬解';
    if (method === 'cpu') return '软件转码';
    if (method === 'browser') return '原画直连';
    return method || '播放';
  }

  function addPlayerInfoRow(parent, label, value) {
    if (value === undefined || value === null || value === '') return;
    const row = makeEl('div', 'player-info-row');
    row.appendChild(makeEl('span', 'player-info-label', label));
    row.appendChild(makeEl('span', 'player-info-value', String(value)));
    parent.appendChild(row);
  }

  function renderPlayerInfo() {
    clearNode(els.playerInfoBody);
    const player = state.player;
    if (!player) {
      addPlayerInfoRow(els.playerInfoBody, '状态', '没有正在播放的视频');
      return;
    }
    const response = player.response || {};
    const item = player.item || {};
    const media = item.media || {};
    const video = media.video || {};
    const audio = media.audio || null;
    const kind = response.kind || player.kind || '';

    const playback = makeEl('div', 'player-info-section');
    playback.appendChild(makeEl('p', 'player-info-section-title', '播放'));
    if (!kind) {
      addPlayerInfoRow(playback, '状态', '正在准备播放…');
    } else if (kind === 'direct') {
      addPlayerInfoRow(playback, '播放方式', '原画直连');
      addPlayerInfoRow(playback, '解码方式', response.decoder || '浏览器直连');
      addPlayerInfoRow(playback, '输出规格', media.container || '原始文件');
      addPlayerInfoRow(playback, '硬件加速', '浏览器端解码');
    } else {
      addPlayerInfoRow(playback, '播放方式', 'HLS 转码');
      addPlayerInfoRow(playback, '转码方式', response.decoder || badgeForMethod(response.method));
      if (response.quality) {
        addPlayerInfoRow(playback, '输出规格', `H.264 · ${dimensionsLabel(response.quality)}`);
      } else {
        addPlayerInfoRow(playback, '输出规格', 'H.264');
      }
      addPlayerInfoRow(playback, '硬件加速', response.hardware ? '是' : '否');
      addPlayerInfoRow(playback, '当前画质', qualityLabelFor(player.quality));
      if (response.session) addPlayerInfoRow(playback, 'HLS 会话', response.session);
      addPlayerInfoRow(playback, '回退', response.fallback ? '是' : '否');
    }
    if (response.start) {
      addPlayerInfoRow(playback, '起始位置', formatPlayerTime(response.start));
    }
    if (response.note) {
      playback.appendChild(makeEl('p', 'player-info-note', response.note));
    }
    els.playerInfoBody.appendChild(playback);

    const source = makeEl('div', 'player-info-section');
    source.appendChild(makeEl('p', 'player-info-section-title', '源文件'));
    addPlayerInfoRow(source, '封装', media.container || '—');
    if (item.iso) addPlayerInfoRow(source, '类型', 'Blu-ray ISO');
    const videoBits = [];
    if (video.codec) videoBits.push(codecLabel(video.codec));
    if (video.profile) videoBits.push(video.profile);
    const videoSize = videoDisplaySize(video);
    if (videoSize.width && videoSize.height) videoBits.push(`${videoSize.width}×${videoSize.height}`);
    if (video.fps) {
      videoBits.push(`${Number(video.fps).toFixed(video.fps === Math.round(video.fps) ? 0 : 2)} fps`);
    }
    if (video.bit_depth) videoBits.push(`${video.bit_depth}-bit`);
    if (video.hdr) videoBits.push(video.hdr);
    addPlayerInfoRow(source, '视频', videoBits.join(' · '));
    if (audio) {
      const audioBits = [audioLabel(audio.codec)];
      const channels = channelsLabel(audio);
      if (channels) audioBits.push(channels);
      const bitrate = formatBitrate(audio.bit_rate);
      if (bitrate) audioBits.push(bitrate);
      addPlayerInfoRow(source, '音频', audioBits.join(' · '));
    } else {
      addPlayerInfoRow(source, '音频', '无音轨');
    }
    if (media.duration) addPlayerInfoRow(source, '时长', formatDuration(media.duration));
    if (media.size) addPlayerInfoRow(source, '文件大小', formatBytes(media.size));
    els.playerInfoBody.appendChild(source);
  }

  function setPlayerInfo(open, { restoreFocus = false } = {}) {
    const visible = Boolean(open && state.player);
    els.playerInfo.hidden = !visible;
    els.playerBadges.setAttribute('aria-expanded', visible ? 'true' : 'false');
    const infoLabel = visible ? '隐藏转码信息' : '查看转码信息';
    els.playerBadges.setAttribute('aria-label', infoLabel);
    els.playerBadges.title = infoLabel;
    if (visible) {
      renderPlayerInfo();
      positionPlayerInfo();
    } else if (restoreFocus && state.player) {
      els.playerBadges.focus({ preventScroll: true });
    }
  }

  function positionPlayerInfo() {
    if (!state.player || els.playerInfo.hidden) return;
    const badgeBox = els.playerBadges.getBoundingClientRect();
    els.playerInfo.style.top = `${Math.max(64, Math.ceil(badgeBox.bottom + 10))}px`;
  }

  function togglePlayerInfo() {
    if (!state.player) return;
    setPlayerInfo(els.playerInfo.hidden);
    showPlayerControls();
  }

  function formatPlayerTime(seconds) {
    const total = Math.max(0, Math.floor(Number(seconds) || 0));
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const secs = total % 60;
    if (hours > 0) {
      return `${hours}:${String(minutes).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
    }
    return `${minutes}:${String(secs).padStart(2, '0')}`;
  }

  function playerDisplayTime(player) {
    if (!player) return 0;
    return Math.max(0, (Number(player.startOffset) || 0) + (Number(els.playerVideo.currentTime) || 0));
  }

  function playbackResumePosition(item) {
    const progress = item && item.progress;
    if (!progress || progress.finished) return 0;
    const position = Math.max(0, Number(progress.position) || 0);
    const duration = Number(progress.duration) || Number((item.media && item.media.duration) || 0);
    if (position < 3) return 0;
    if (duration > 0 && (position / duration >= 0.95 || (duration > 10 && position >= duration - 5))) return 0;
    return position;
  }

  async function fetchPlaybackProgress(item) {
    if (!item || !item.id) return;
    try {
      const data = await api(`/api/progress/${encodeURIComponent(item.id)}`, { timeoutMs: 6000 });
      item.progress = data && data.item ? data.item : null;
    } catch (error) {
      /* 保留已有缓存，网络不可用时仍可从头播放 */
    }
  }

  async function resumeStartFor(item) {
    await fetchPlaybackProgress(item);
    return playbackResumePosition(item);
  }

  function savePlaybackProgress(item, position, duration, options = {}) {
    if (!item || !item.id) return;
    const { beacon = false } = options;
    const pos = Math.max(0, Number(position) || 0);
    const dur = Math.max(0, Number(duration) || 0);
    const clamped = dur > 0 ? Math.min(pos, dur) : pos;
    const nearEnd = dur > 0 && (
      clamped / dur >= 0.95 || (dur > 10 && clamped >= dur - 5)
    );
    const finished = Boolean(options.finished) || nearEnd;
    const finalPosition = finished && dur > 0 ? dur : clamped;
    item.progress = {
      position: finalPosition,
      duration: dur,
      updated_at: Date.now() / 1000,
      finished,
    };
    const url = `/api/progress/${encodeURIComponent(item.id)}`;
    const payload = { position: finalPosition, duration: dur, finished };
    if (beacon && navigator.sendBeacon) {
      try {
        const blob = new Blob([JSON.stringify(payload)], { type: 'application/json' });
        if (navigator.sendBeacon(url, blob)) return;
      } catch (error) {
        /* 继续使用 fetch */
      }
    }
    void api(url, { method: 'POST', body: payload, timeoutMs: 6000 }).catch(() => {});
  }

  function savePlayerProgress(player, options = {}) {
    if (!player || !player.item || !player.kind) return;
    const { force = false, finished = false, beacon = false } = options;
    if (player.busy && !force && !finished) return;
    const position = Math.max(0, Number(playerDisplayTime(player)) || 0);
    const duration = Number(player.totalDuration) || Number((player.item.media && player.item.media.duration) || 0);
    if (!(position > 0) && !finished) return;
    const now = Date.now();
    if (!force && now - (player.lastProgressSaveAt || 0) < 5000) return;
    player.lastProgressSaveAt = now;
    savePlaybackProgress(player.item, position, duration, { finished, beacon });
  }

  function playerBufferedDisplay(player) {
    if (!player) return 0;
    let end = 0;
    try {
      const ranges = els.playerVideo.buffered;
      for (let index = 0; index < ranges.length; index += 1) {
        end = Math.max(end, Number(ranges.end(index)) || 0);
      }
    } catch (error) {
      end = 0;
    }
    return Math.max(0, (Number(player.startOffset) || 0) + end);
  }

  function parseSubtitleTime(value) {
    let text = String(value || '').trim().replace(',', '.');
    const parts = text.split(':');
    if (parts.length < 2 || parts.length > 3) return null;
    let seconds = 0;
    for (const part of parts) {
      const number = Number(part);
      if (!Number.isFinite(number)) return null;
      seconds = seconds * 60 + number;
    }
    return seconds;
  }

  function cleanSubtitleText(value) {
    let text = String(value || '');
    text = text.replace(/\\N/g, '\n').replace(/\\n/g, '\n').replace(/\\h/g, ' ');
    text = text.replace(/\{[^}]*\}/g, '');
    text = text.replace(/<br\s*\/?>/gi, '\n').replace(/<[^>]+>/g, '');
    text = text
      .replace(/&nbsp;/g, ' ')
      .replace(/&#39;/g, "'")
      .replace(/&quot;/g, '"')
      .replace(/&lt;/g, '<')
      .replace(/&gt;/g, '>')
      .replace(/&amp;/g, '&');
    return text.trim();
  }

  function parseWebVTT(text) {
    const normalized = String(text || '')
      .replace(/\r\n?/g, '\n')
      .replace(/\n[ \t]*\n/g, '\n\n');
    const blocks = normalized.split(/\n{2,}/);
    const cues = [];
    for (const block of blocks) {
      const lines = block.split('\n');
      const timingIndex = lines.findIndex((line) => line.includes('-->'));
      if (timingIndex < 0) continue;
      const timing = lines[timingIndex];
      const arrow = timing.indexOf('-->');
      const start = parseSubtitleTime(timing.slice(0, arrow));
      const endField = timing.slice(arrow + 3).trim().split(/\s+/)[0];
      const end = parseSubtitleTime(endField);
      if (!(Number.isFinite(start) && Number.isFinite(end) && end > start)) continue;
      const cueText = cleanSubtitleText(lines.slice(timingIndex + 1).join('\n'));
      if (cueText) cues.push({ start, end, text: cueText });
    }
    return cues.sort((left, right) => left.start - right.start || left.end - right.end);
  }

  function isChineseSubtitleTrack(track) {
    const language = String((track && track.language) || '').toLowerCase();
    if (language.startsWith('zh')) return true;
    const label = String((track && track.label) || '');
    return label.includes('中文') || label.includes('简体') || label.includes('繁体');
  }

  function preferredPlayerSubtitle(player) {
    const tracks = (player && player.subtitleTracks) || [];
    if (!tracks.length) return null;
    const chinese = tracks.find(isChineseSubtitleTrack);
    if (chinese) return chinese;
    const defaultTrack = tracks.find((track) => track.default === true);
    return defaultTrack || tracks[0];
  }

  async function fetchSubtitleText(url, signal) {
    const response = await fetch(url, {
      cache: 'no-store',
      signal,
      headers: { Accept: 'text/vtt' },
    });
    if (!response.ok) {
      let message = `字幕加载失败（HTTP ${response.status}）`;
      try {
        const data = await response.json();
        if (data && (data.error || data.message)) message = data.error || data.message;
      } catch (error) {
        /* 继续使用 HTTP 状态提示 */
      }
      throw new Error(message);
    }
    return response.text();
  }

  function subtitleOffsetText(value) {
    const offset = Number(value) || 0;
    if (Math.abs(offset) < 0.05) return '同步';
    const amount = Math.abs(offset).toFixed(1);
    return offset > 0 ? `延后 ${amount} 秒` : `提前 ${amount} 秒`;
  }

  function updatePlayerSubtitleAt(player, time) {
    if (!player || !els.playerSubtitle) return;
    if (!player.selectedSubtitleId || !player.subtitleCues || !player.subtitleCues.length) {
      els.playerSubtitle.hidden = true;
      els.playerSubtitle.textContent = '';
      return;
    }
    const adjusted = Number(time) - (Number(player.subtitleOffset) || 0);
    const lines = [];
    for (const cue of player.subtitleCues) {
      if (cue.start > adjusted) break;
      if (adjusted <= cue.end) lines.push(cue.text);
    }
    if (!lines.length) {
      els.playerSubtitle.hidden = true;
      els.playerSubtitle.textContent = '';
      return;
    }
    els.playerSubtitle.textContent = lines.join('\n');
    els.playerSubtitle.hidden = false;
  }

  function setPlayerSubtitleMenu(open, { restoreFocus = false } = {}) {
    const player = state.player;
    if (!player || !els.playerSubtitleControl) return;
    const visible = Boolean(open) && !els.playerSubtitleControl.hidden;
    player.subtitleMenuOpen = visible;
    els.playerSubtitleMenu.hidden = !visible;
    els.playerSubtitleBtn.setAttribute('aria-expanded', visible ? 'true' : 'false');
    if (visible) {
      els.playerLayer.classList.remove('controls-hidden');
      player.controlsHidden = false;
      window.clearTimeout(player.controlsTimer);
      player.controlsTimer = null;
      renderPlayerSubtitleMenu(player);
    } else if (state.player === player) {
      showPlayerControls();
      if (restoreFocus) els.playerSubtitleBtn.focus({ preventScroll: true });
    }
  }

  function clearPlayerSubtitleSelection(player) {
    if (!player) return;
    player.subtitleRequestId += 1;
    if (player.subtitleController) {
      try {
        player.subtitleController.abort();
      } catch (error) {
        /* 忽略 */
      }
      player.subtitleController = null;
    }
    player.selectedSubtitleId = null;
    player.subtitleCues = [];
    player.subtitleLoading = false;
    player.subtitleError = null;
    renderPlayerSubtitleMenu(player);
    updatePlayerSubtitleAt(player, playerDisplayTime(player));
  }

  async function loadPlayerSubtitle(player, trackId) {
    if (!player || !player.subtitleTracks) return;
    const track = player.subtitleTracks.find((entry) => entry.id === trackId);
    if (!track || !track.url) return;
    player.subtitleRequestId += 1;
    const requestId = player.subtitleRequestId;
    if (player.subtitleController) {
      try {
        player.subtitleController.abort();
      } catch (error) {
        /* 忽略 */
      }
    }
    const controller = new AbortController();
    player.subtitleController = controller;
    player.selectedSubtitleId = track.id;
    player.subtitleCues = [];
    player.subtitleLoading = true;
    player.subtitleError = null;
    renderPlayerSubtitleMenu(player);
    updatePlayerSubtitleAt(player, playerDisplayTime(player));
    try {
      const text = await fetchSubtitleText(track.url, controller.signal);
      if (state.player !== player || requestId !== player.subtitleRequestId) return;
      player.subtitleCues = parseWebVTT(text);
      player.subtitleLoading = false;
      if (!player.subtitleCues.length) {
        player.subtitleError = '字幕为空或格式无法解析';
      }
      renderPlayerSubtitleMenu(player);
      updatePlayerSubtitleAt(player, playerDisplayTime(player));
    } catch (error) {
      if (error && error.name === 'AbortError') return;
      if (state.player !== player || requestId !== player.subtitleRequestId) return;
      player.subtitleLoading = false;
      player.subtitleError = (error && error.message) || '字幕加载失败';
      renderPlayerSubtitleMenu(player);
      updatePlayerSubtitleAt(player, playerDisplayTime(player));
    }
  }

  function adjustPlayerSubtitleOffset(delta) {
    const player = state.player;
    if (!player) return;
    player.subtitleOffset = Math.round(Math.min(60, Math.max(-60, (Number(player.subtitleOffset) || 0) + delta)) * 10) / 10;
    renderPlayerSubtitleMenu(player);
    updatePlayerSubtitleAt(player, playerDisplayTime(player));
  }

  function renderPlayerSubtitleMenu(player) {
    if (!els.playerSubtitleList) return;
    const tracks = (player && player.subtitleTracks) || [];
    clearNode(els.playerSubtitleList);
    const selectedId = (player && player.selectedSubtitleId) || '';

    const off = makeEl('button', 'player-subtitle-option', '关闭字幕');
    off.type = 'button';
    off.setAttribute('role', 'menuitemradio');
    off.setAttribute('aria-checked', selectedId ? 'false' : 'true');
    if (!selectedId) off.classList.add('is-selected');
    off.addEventListener('click', () => {
      clearPlayerSubtitleSelection(player);
      setPlayerSubtitleMenu(false);
    });
    els.playerSubtitleList.appendChild(off);

    for (const track of tracks) {
      const option = makeEl('button', 'player-subtitle-option', track.label || '字幕');
      option.type = 'button';
      option.dataset.subtitleTrack = track.id;
      option.title = track.filename || track.label || '字幕';
      option.setAttribute('role', 'menuitemradio');
      option.setAttribute('aria-checked', selectedId === track.id ? 'true' : 'false');
      if (selectedId === track.id) option.classList.add('is-selected');
      option.addEventListener('click', () => {
        setPlayerSubtitleMenu(false);
        void loadPlayerSubtitle(player, track.id);
      });
      els.playerSubtitleList.appendChild(option);
    }

    if (player && player.subtitleLoading) {
      els.playerSubtitleList.appendChild(
        makeEl('div', 'player-subtitle-status', '字幕加载中…')
      );
    }
    if (player && player.subtitleError) {
      els.playerSubtitleList.appendChild(
        makeEl('div', 'player-subtitle-status is-error', player.subtitleError)
      );
    }

    if (els.playerSubtitleControl) {
      els.playerSubtitleControl.hidden = tracks.length === 0;
      els.playerSubtitleControl.classList.toggle('is-active', Boolean(selectedId));
    }
    if (els.playerSubtitleDelay) {
      els.playerSubtitleDelay.hidden = !selectedId;
    }
    if (els.playerSubtitleOffsetLabel) {
      els.playerSubtitleOffsetLabel.textContent = `字幕时间：${subtitleOffsetText(player && player.subtitleOffset)}`;
    }
  }

  function setupPlayerSubtitles(player) {
    if (!player) return;
    player.subtitleTracks = Array.isArray(player.item && player.item.subtitles)
      ? player.item.subtitles
      : [];
    player.selectedSubtitleId = null;
    player.subtitleCues = [];
    player.subtitleOffset = 0;
    player.subtitleLoading = false;
    player.subtitleError = null;
    player.subtitleRequestId = 0;
    player.subtitleController = null;
    player.subtitleMenuOpen = false;
    els.playerSubtitle.hidden = true;
    els.playerSubtitle.textContent = '';
    els.playerSubtitleMenu.hidden = true;
    els.playerSubtitleBtn.setAttribute('aria-expanded', 'false');
    renderPlayerSubtitleMenu(player);
    updatePlayerSubtitleAt(player, playerDisplayTime(player));
    if (player.subtitleTracks.length) {
      const preferred = preferredPlayerSubtitle(player);
      if (preferred) void loadPlayerSubtitle(player, preferred.id);
    }
  }

  function resetPlayerSubtitleUI() {
    if (els.playerSubtitle) {
      els.playerSubtitle.hidden = true;
      els.playerSubtitle.textContent = '';
    }
    if (els.playerSubtitleControl) els.playerSubtitleControl.hidden = true;
    if (els.playerSubtitleMenu) els.playerSubtitleMenu.hidden = true;
    if (els.playerSubtitleBtn) els.playerSubtitleBtn.setAttribute('aria-expanded', 'false');
    if (els.playerSubtitleList) clearNode(els.playerSubtitleList);
    if (els.playerRateBadge) els.playerRateBadge.hidden = true;
  }

  function endPlayerFastForward(player) {
    if (!player) return;
    window.clearTimeout(player.longPressTimer);
    player.longPressTimer = null;
    if (!player.fastForwarding) return;
    player.fastForwarding = false;
    try {
      els.playerVideo.playbackRate = 1;
    } catch (error) {
      /* 忽略 */
    }
    if (els.playerRateBadge) els.playerRateBadge.hidden = true;
  }

  function beginPlayerFastForward(player) {
    if (!player || state.player !== player) return;
    const video = els.playerVideo;
    if (player.busy || video.paused || video.ended || player.fastForwarding) return;
    player.fastForwarding = true;
    try {
      video.playbackRate = 2;
    } catch (error) {
      player.fastForwarding = false;
      return;
    }
    if (els.playerRateBadge) els.playerRateBadge.hidden = false;
  }

  function finishPlayerLongPress(player) {
    if (!player) return;
    window.clearTimeout(player.longPressTimer);
    player.longPressTimer = null;
    if (!player.fastForwarding) return;
    player.suppressClick = true;
    endPlayerFastForward(player);
    window.setTimeout(() => {
      if (state.player === player) player.suppressClick = false;
    }, 700);
  }

  function paintPlayerTimeline(player, currentDisplay, bufferedDisplay) {
    const total = Number(player.totalDuration) || 0;
    const known = total > 0;
    const current = Math.max(0, Number(currentDisplay) || 0);
    const buffered = Math.max(current, Number(bufferedDisplay) || 0);
    const clampedCurrent = known ? Math.min(current, total) : current;
    const clampedBuffered = known ? Math.min(buffered, total) : buffered;
    els.playerCurrent.textContent = formatPlayerTime(clampedCurrent);
    els.playerDuration.textContent = known ? formatPlayerTime(total) : '--:--';
    els.playerSeek.max = known ? String(total) : '0';
    els.playerSeek.disabled = !player.canSeek || !known;
    els.playerSeek.setAttribute(
      'aria-valuetext',
      known ? `${formatPlayerTime(clampedCurrent)} / ${formatPlayerTime(total)}` : formatPlayerTime(clampedCurrent)
    );
    if (!player.dragging) {
      els.playerSeek.value = String(clampedCurrent);
    }
    const playedPercent = known ? (clampedCurrent / total) * 100 : 0;
    const bufferedPercent = known ? (clampedBuffered / total) * 100 : 0;
    els.playerPlayed.style.width = `${Math.max(0, Math.min(100, playedPercent))}%`;
    els.playerBuffered.style.width = `${Math.max(0, Math.min(100, Math.max(playedPercent, bufferedPercent)))}%`;
    els.playerTimelineThumb.style.left = `${Math.max(0, Math.min(100, playedPercent))}%`;
    updatePlayerSubtitleAt(player, clampedCurrent);
  }

  function updatePlayerTimeline() {
    const player = state.player;
    if (!player || player.dragging) return;
    paintPlayerTimeline(player, playerDisplayTime(player), playerBufferedDisplay(player));
  }

  function playerIsFullscreen() {
    return document.fullscreenElement === els.playerStage
      || document.fullscreenElement === els.playerLayer;
  }

  function updatePlayerControlIcons() {
    const video = els.playerVideo;
    const paused = video.paused || video.ended;
    els.playerPlayIcon.innerHTML = paused ? SVG.play : SVG.pause;
    els.playerPlayToggle.setAttribute('aria-label', paused ? '播放' : '暂停');
    const muted = Boolean(video.muted);
    els.playerMuteIcon.innerHTML = muted ? SVG.mute : SVG.volume;
    els.playerMute.setAttribute('aria-label', muted ? '取消静音' : '静音');
    els.playerMute.setAttribute('aria-pressed', muted ? 'true' : 'false');
    const fullscreen = playerIsFullscreen();
    els.playerFullscreenIcon.innerHTML = fullscreen ? SVG.exitFullscreen : SVG.fullscreen;
    els.playerFullscreen.setAttribute('aria-label', fullscreen ? '退出全屏' : '全屏');
  }

  function qualityLabelFor(value) {
    if (value === 'original') return '原画';
    if (value === '1080') return '1080P';
    if (value === '720') return '720P';
    if (value === '480') return '480P';
    return value || '原画';
  }

  function syncPlayerQualityControl(player) {
    if (!player) return;
    const quality = ['original', '1080', '720', '480'].includes(player.quality)
      ? player.quality
      : 'original';
    if (els.playerQuality.value !== quality) els.playerQuality.value = quality;
    els.playerQuality.disabled = Boolean(
      player.busy
      || !player.kind
      || !els.playerError.hidden
      || !els.playerStart.hidden
      || !els.playerLoading.hidden
    );
  }

  function schedulePlayerControlsHide() {
    const player = state.player;
    if (!player) return;
    window.clearTimeout(player.controlsTimer);
    player.controlsTimer = null;
    if (
      !player.started
      || player.dragging
      || player.controlsHover
      || player.subtitleMenuOpen
      || player.fastForwarding
      || !els.playerError.hidden
      || !els.playerStart.hidden
      || !els.playerLoading.hidden
      || els.playerVideo.paused
      || els.playerControls.contains(document.activeElement)
    ) {
      return;
    }
    player.controlsTimer = window.setTimeout(() => {
      const current = state.player;
      if (!current || current !== player) return;
      if (current.dragging || current.controlsHover) return;
      if (
        !els.playerError.hidden
        || !els.playerStart.hidden
        || !els.playerLoading.hidden
        || els.playerVideo.paused
        || els.playerControls.contains(document.activeElement)
      ) {
        return;
      }
      els.playerLayer.classList.add('controls-hidden');
      current.controlsHidden = true;
    }, 2600);
  }

  function showPlayerControls() {
    const player = state.player;
    if (!player) return;
    els.playerLayer.classList.remove('controls-hidden');
    player.controlsHidden = false;
    schedulePlayerControlsHide();
  }

  function applyPlayerOrientation(player) {
    if (!player) return;
    const meta = (player.item && player.item.media && player.item.media.video) || {};
    let width = Number(els.playerVideo.videoWidth) || 0;
    let height = Number(els.playerVideo.videoHeight) || 0;
    if (!width || !height) {
      width = Number(meta.display_width) || Number(meta.width) || 0;
      height = Number(meta.display_height) || Number(meta.height) || 0;
    }
    const portrait = width > 0 && height > 0 && height > width;
    els.playerLayer.classList.toggle('is-portrait', portrait);
    if (width > 0 && height > 0) {
      els.playerStage.style.setProperty('--video-aspect', (width / height).toFixed(6));
    } else {
      els.playerStage.style.removeProperty('--video-aspect');
    }
    player.portrait = portrait;
  }

  function openPlayer(item, mode, quality, start = 0, queue = null) {
    closeCardMenu({ restoreFocus: false });
    if (state.player) closePlayer({ restoreFocus: false });
    const player = {
      seq: ++state.playSeq,
      item,
      mode,
      quality: quality || 'original',
      trigger: document.activeElement,
      requestId: 0,
      controller: null,
      hls: null,
      session: null,
      kind: null,
      response: null,
      queue: queue || null,
      started: false,
      busy: true,
      canSeek: false,
      errorShown: false,
      startShown: false,
      mediaRecovered: false,
      resumeAfterLoad: true,
      dragging: false,
      startOffset: Math.max(0, Number(start) || 0),
      totalDuration: Number((item.media && item.media.duration) || 0),
      pendingDirectStart: 0,
      controlsTimer: null,
      controlsHidden: false,
      controlsHover: false,
      retryMode: null,
      retryStart: 0,
      subtitleTracks: [],
      selectedSubtitleId: null,
      subtitleCues: [],
      subtitleOffset: 0,
      subtitleLoading: false,
      subtitleError: null,
      subtitleRequestId: 0,
      subtitleController: null,
      subtitleMenuOpen: false,
      longPressTimer: null,
      fastForwarding: false,
    };
    state.player = player;
    setPlayerInfo(false);
    const video = els.playerVideo;
    video.controls = false;
    video.pause();
    video.removeAttribute('src');
    video.load();
    els.playerLayer.hidden = false;
    els.playerLayer.classList.remove('controls-hidden');
    applyPlayerOrientation(player);
    els.playerError.hidden = true;
    els.playerStart.hidden = true;
    els.playerBuffering.hidden = true;
    els.playerLoading.hidden = false;
    els.playerRetry.textContent = '重试';
    setTitleText(els.playerTitle, item.title || item.filename, { eager: true });
    els.playerKicker.textContent = playerKickerFor(item);
    const copy = initialPlayerCopy(item, mode);
    setPlayerLoading(copy.title, copy.subtitle);
    setPlayerBadges([{ text: '准备中' }]);
    paintPlayerTimeline(player, player.startOffset, player.startOffset);
    updatePlayerControlIcons();
    syncPlayerQualityControl(player);
    syncBodyLock();
    resetPlayerSubtitleUI();
    setupPlayerSubtitles(player);
    window.requestAnimationFrame(() => els.playerClose.focus({ preventScroll: true }));
    void startPlaybackRequest(player, {
      start,
      mode,
      quality: player.quality,
      initial: true,
      resume: true,
    });
  }

  function applyPlaybackDescriptor(player, data) {
    if (data.kind === 'direct') {
      setPlayerLoading('正在打开原始文件…', data.decoder || '浏览器解码原始文件');
      setPlayerBadges([
        { text: '原画直连', className: 'live' },
        { text: (player.item.media && player.item.media.container) || '原始文件' },
      ]);
      if (!els.playerInfo.hidden) {
        renderPlayerInfo();
        positionPlayerInfo();
      }
      return;
    }
    const quality = dimensionsLabel(data.quality);
    setPlayerLoading(
      '正在连接视频流…',
      `${data.decoder || badgeForMethod(data.method)}${quality ? ` · ${quality}` : ''}`
    );
    const badges = [
      { text: badgeForMethod(data.method), className: data.hardware ? 'accent' : '' },
    ];
    if (quality) badges.push({ text: `H.264 · ${quality}` });
    setPlayerBadges(badges);
    if (!els.playerInfo.hidden) {
      renderPlayerInfo();
      positionPlayerInfo();
    }
  }

  function stopSession(session) {
    if (!session) return;
    const url = `/api/session/${encodeURIComponent(session)}/stop`;
    try {
      if (navigator.sendBeacon) {
        const blob = new Blob(['{}'], { type: 'application/json' });
        if (navigator.sendBeacon(url, blob)) return;
      }
    } catch (error) {
      /* 尝试普通请求 */
    }
    try {
      void fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: '{}',
        keepalive: true,
      });
    } catch (error) {
      /* 会话最终会由服务端清理 */
    }
  }

  function teardownActivePlayback(player) {
    endPlayerFastForward(player);
    window.clearTimeout(player.controlsTimer);
    player.controlsTimer = null;
    if (player.hls) {
      const hls = player.hls;
      player.hls = null;
      try {
        hls.destroy();
      } catch (error) {
        /* 忽略销毁异常 */
      }
    }
    if (player.session) {
      const session = player.session;
      player.session = null;
      stopSession(session);
    }
    player.kind = null;
    player.started = false;
    player.mediaRecovered = false;
    try {
      const video = els.playerVideo;
      video.pause();
      video.removeAttribute('src');
      video.load();
    } catch (error) {
      /* 忽略 */
    }
    player.busy = true;
    player.canSeek = false;
  }

  async function startPlaybackRequest(player, {
    start = 0,
    mode = player.mode,
    quality = player.quality,
    initial = false,
    resume = true,
    loadingTitle = '正在跳转…',
  } = {}) {
    if (state.player !== player) return;
    if (player.controller) {
      try {
        player.controller.abort();
      } catch (error) {
        /* 忽略 */
      }
    }
    player.requestId += 1;
    const requestId = player.requestId;
    const controller = new AbortController();
    player.controller = controller;
    player.mode = mode;
    player.quality = quality;
    player.startOffset = Math.max(0, Number(start) || 0);
    player.pendingDirectStart = 0;
    player.resumeAfterLoad = Boolean(resume);
    player.errorShown = false;
    player.busy = true;
    player.canSeek = false;
    player.dragging = false;
    teardownActivePlayback(player);
    window.clearTimeout(player.controlsTimer);
    player.controlsTimer = null;
    els.playerLayer.classList.remove('controls-hidden');
    els.playerError.hidden = true;
    els.playerStart.hidden = true;
    els.playerBuffering.hidden = true;
    els.playerLoading.hidden = false;
    if (!initial) {
      setPlayerLoading(
        loadingTitle,
        `${formatPlayerTime(player.startOffset)} / ${player.totalDuration > 0 ? formatPlayerTime(player.totalDuration) : '--:--'}`
      );
    }
    paintPlayerTimeline(player, player.startOffset, player.startOffset);
    syncPlayerQualityControl(player);
    try {
      const data = await api(`/api/play/${encodeURIComponent(player.item.id)}`, {
        method: 'POST',
        body: { mode, quality, start: player.startOffset },
        signal: controller.signal,
        timeoutMs: 300000,
      });
      if (state.player !== player || requestId !== player.requestId) {
        if (data && data.session) stopSession(data.session);
        return;
      }
      player.session = data.session || null;
      player.kind = data.kind;
      player.response = data;
      const responseStart = Number(data.start) || 0;
      if (data.kind === 'direct') {
        player.startOffset = 0;
        player.pendingDirectStart = responseStart;
      } else {
        player.startOffset = responseStart;
        player.pendingDirectStart = 0;
      }
      applyPlaybackDescriptor(player, data);
      if (data.note) showToast(data.note, 4500);
      if (data.kind === 'direct') {
        els.playerVideo.src = data.url;
        els.playerVideo.load();
      } else if (data.kind === 'hls') {
        setupHls(player, data);
      } else {
        showPlayerError(player, '无法开始播放', '服务返回了未知的播放方式');
      }
    } catch (error) {
      if (state.player !== player || requestId !== player.requestId) return;
      if (error && error.name === 'AbortError') return;
      showPlayerError(player, '无法开始播放', (error && error.message) || '播放请求失败');
    }
  }

  function setupHls(player, data) {
    const video = els.playerVideo;
    const HlsClass = window.Hls;
    if (HlsClass && HlsClass.isSupported()) {
      const media = player.item.media || {};
      const codecs = media.audio ? 'avc1.42E01E, mp4a.40.2' : 'avc1.42E01E';
      const codecSupported = Boolean(
        window.MediaSource
        && window.MediaSource.isTypeSupported(`video/mp4; codecs="${codecs}"`)
      );
      if (!codecSupported) {
        showPlayerError(
          player,
          '当前浏览器缺少 H.264 解码能力',
          '请使用 Chrome、Edge 或 Safari 等支持 H.264 / AAC 的浏览器。'
        );
        return;
      }
      const hls = new HlsClass({
        startPosition: 0,
        enableWorker: true,
        lowLatencyMode: false,
        backBufferLength: 60,
        maxBufferLength: 30,
        maxMaxBufferLength: 120,
        manifestLoadingMaxRetry: 5,
        fragLoadingMaxRetry: 8,
      });
      player.hls = hls;
      hls.on(HlsClass.Events.MANIFEST_PARSED, () => {
        if (state.player !== player || player.hls !== hls) return;
        player.busy = false;
        player.canSeek = Number(player.totalDuration) > 0;
        updatePlayerControlIcons();
        updatePlayerTimeline();
        if (player.resumeAfterLoad) {
          attemptPlay(player);
        } else {
          els.playerLoading.hidden = true;
          els.playerStart.hidden = true;
          els.playerBuffering.hidden = true;
          showPlayerControls();
          updatePlayerTimeline();
        }
        syncPlayerQualityControl(player);
      });
      hls.on(HlsClass.Events.ERROR, (event, info) => {
        if (!info || !info.fatal) return;
        if (state.player !== player || player.hls !== hls) return;
        if (
          info.type === HlsClass.ErrorTypes.MEDIA_ERROR
          && !player.mediaRecovered
        ) {
          player.mediaRecovered = true;
          try {
            hls.recoverMediaError();
            return;
          } catch (error) {
            /* 显示错误 */
          }
        }
        const detail = [info.type, info.details].filter(Boolean).join(' / ') || '视频流异常';
        showPlayerError(player, '视频流播放失败', detail);
      });
      hls.loadSource(data.url);
      hls.attachMedia(video);
      return;
    }
    if (video.canPlayType('application/vnd.apple.mpegurl')) {
      video.src = data.url;
      video.load();
      return;
    }
    showPlayerError(player, '当前浏览器无法播放 HLS', '请使用支持 Media Source Extensions 的现代浏览器。');
  }

  function attemptPlay(player) {
    if (state.player !== player) return;
    player.resumeAfterLoad = true;
    let promise;
    try {
      promise = els.playerVideo.play();
    } catch (error) {
      showPlayerError(player, '无法开始播放', error.message || String(error));
      return;
    }
    if (promise && typeof promise.catch === 'function') {
      promise.catch((error) => {
        if (state.player !== player) return;
        if (error && error.name === 'NotAllowedError') {
          showPlayerStart(player);
        } else if (error && error.name === 'AbortError') {
          /* 切换源 / 关闭时产生 */
        } else {
          showPlayerError(player, '无法开始播放', (error && error.message) || String(error));
        }
      });
    }
  }

  function showPlayerStart(player) {
    if (state.player !== player) return;
    player.startShown = true;
    player.busy = false;
    els.playerLoading.hidden = true;
    els.playerBuffering.hidden = true;
    els.playerStart.hidden = false;
    window.clearTimeout(player.controlsTimer);
    player.controlsTimer = null;
    syncPlayerQualityControl(player);
  }

  function showPlayerError(player, title, detail) {
    if (state.player !== player || player.errorShown) return;
    const wasDirect = player.kind === 'direct' || (!player.kind && player.mode === 'direct');
    if (wasDirect && player.item) {
      let start = playerDisplayTime(player);
      if (!(start > 0.01)) {
        start = Number(player.pendingDirectStart)
          || Number(player.startOffset)
          || Number(player.retryStart)
          || 0;
      }
      const item = player.item;
      const quality = defaultTranscodeQuality(item);
      const queue = player.queue;
      closePlayer({ restoreFocus: false });
      openPlayer(item, 'transcode', quality, start, queue);
      showToast('直连播放不可用，已自动切换转码', 3500);
      return;
    }
    player.errorShown = true;
    player.busy = false;
    player.canSeek = false;
    player.retryMode = wasDirect ? 'transcode' : (player.mode || 'auto');
    player.retryStart = playerDisplayTime(player);
    els.playerRetry.textContent = wasDirect ? '改为转码播放' : '重试';
    els.playerLoading.hidden = true;
    els.playerStart.hidden = true;
    els.playerBuffering.hidden = true;
    els.playerErrorTitle.textContent = title || '无法开始播放';
    els.playerErrorDetail.textContent = detail || '';
    els.playerError.hidden = false;
    window.clearTimeout(player.controlsTimer);
    player.controlsTimer = null;
    if (player.hls) {
      const hls = player.hls;
      player.hls = null;
      try {
        hls.destroy();
      } catch (error) {
        /* 忽略销毁异常 */
      }
    }
    if (player.session) {
      const session = player.session;
      player.session = null;
      stopSession(session);
    }
    syncPlayerQualityControl(player);
    updatePlayerTimeline();
  }

  function closePlayer({ restoreFocus = true } = {}) {
    const player = state.player;
    if (!player) return;
    window.clearTimeout(player.longPressTimer);
    player.longPressTimer = null;
    endPlayerFastForward(player);
    if (player.subtitleController) {
      try {
        player.subtitleController.abort();
      } catch (error) {
        /* 忽略 */
      }
      player.subtitleController = null;
    }
    player.subtitleMenuOpen = false;
    resetPlayerSubtitleUI();
    savePlayerProgress(player, { force: true, beacon: true });
    setPlayerInfo(false);
    state.player = null;
    if (player.controller) {
      try {
        player.controller.abort();
      } catch (error) {
        /* 忽略 */
      }
    }
    teardownActivePlayback(player);
    if (playerIsFullscreen() && document.exitFullscreen) {
      try {
        void document.exitFullscreen();
      } catch (error) {
        /* 忽略 */
      }
    }
    els.playerLayer.hidden = true;
    els.playerLayer.classList.remove('controls-hidden');
    els.playerLayer.classList.remove('is-portrait');
    els.playerStage.style.removeProperty('--video-aspect');
    els.playerLoading.hidden = true;
    els.playerStart.hidden = true;
    els.playerError.hidden = true;
    els.playerBuffering.hidden = true;
    els.playerBadges.replaceChildren();
    els.playerSeek.disabled = true;
    syncBodyLock();
    if (restoreFocus && player.trigger && player.trigger.isConnected) {
      player.trigger.focus({ preventScroll: true });
    }
  }

  async function switchPlayerQuality(quality) {
    const player = state.player;
    if (!player || player.busy || !player.kind) return;
    if (!['original', '1080', '720', '480'].includes(quality)) return;
    if (quality === player.quality) {
      syncPlayerQualityControl(player);
      return;
    }
    savePlayerProgress(player, { force: true });
    const target = playerDisplayTime(player);
    const resume = !els.playerVideo.paused && !els.playerVideo.ended;
    const mode = quality === 'original' && !isIsoItem(player.item) ? 'direct' : 'transcode';
    player.quality = quality;
    player.mode = mode;
    player.resumeAfterLoad = resume;
    player.busy = true;
    player.canSeek = false;
    player.errorShown = false;
    player.startOffset = target;
    els.qualitySelect.value = quality;
    els.playerLayer.classList.remove('controls-hidden');
    els.playerError.hidden = true;
    els.playerStart.hidden = true;
    els.playerBuffering.hidden = true;
    els.playerLoading.hidden = false;
    setPlayerLoading(
      '正在切换分辨率…',
      `${qualityLabelFor(quality)}${player.totalDuration > 0 ? ` · ${formatPlayerTime(target)} / ${formatPlayerTime(player.totalDuration)}` : ''}`
    );
    paintPlayerTimeline(player, target, target);
    syncPlayerQualityControl(player);
    await startPlaybackRequest(player, {
      start: target,
      mode,
      quality,
      initial: false,
      resume,
      loadingTitle: '正在切换分辨率…',
    });
  }

  async function restartHlsAt(player, target) {
    if (!player || state.player !== player) return;
    savePlayerProgress(player, { force: true });
    const resume = !els.playerVideo.paused && !els.playerVideo.ended;
    player.startOffset = Math.max(0, Number(target) || 0);
    player.busy = true;
    player.canSeek = false;
    player.resumeAfterLoad = resume;
    els.playerLoading.hidden = false;
    els.playerStart.hidden = true;
    els.playerError.hidden = true;
    els.playerBuffering.hidden = true;
    setPlayerLoading(
      '正在跳转…',
      `${formatPlayerTime(player.startOffset)} / ${player.totalDuration > 0 ? formatPlayerTime(player.totalDuration) : '--:--'}`
    );
    const restartMode = (player.mode === 'auto' || player.mode === 'direct') ? 'transcode' : player.mode;
    await startPlaybackRequest(player, {
      start: player.startOffset,
      mode: restartMode,
      quality: player.quality,
      initial: false,
      resume,
    });
  }

  async function seekPlayerTo(target) {
    const player = state.player;
    if (!player || player.busy || !player.canSeek) return;
    const total = Number(player.totalDuration) || 0;
    let position = Math.max(0, Number(target) || 0);
    if (total > 0) {
      position = Math.min(position, Math.max(0, total - 0.5));
    }
    if (player.kind === 'hls') {
      const video = els.playerVideo;
      const duration = Number(video.duration);
      const withinSession = position >= player.startOffset - 0.05
        && Number.isFinite(duration)
        && position <= player.startOffset + duration - 0.25;
      if (withinSession) {
        try {
          video.currentTime = Math.max(0, position - player.startOffset);
        } catch (error) {
          /* 忽略 */
        }
        updatePlayerTimeline();
        showPlayerControls();
        return;
      }
      showPlayerControls();
      await restartHlsAt(player, position);
      return;
    }
    if (player.kind === 'direct') {
      try {
        els.playerVideo.currentTime = position;
      } catch (error) {
        /* 忽略 */
      }
      updatePlayerTimeline();
      showPlayerControls();
    }
  }

  function togglePlayerPlayback(player) {
    if (!player || state.player !== player) return;
    const video = els.playerVideo;
    if (video.paused || video.ended) {
      attemptPlay(player);
    } else {
      video.pause();
    }
  }

  function togglePlayerMute(player) {
    if (!player || state.player !== player) return;
    const video = els.playerVideo;
    video.muted = !video.muted;
    updatePlayerControlIcons();
    showPlayerControls();
  }

  async function togglePlayerFullscreen(player) {
    if (!player || state.player !== player) return;
    try {
      if (document.fullscreenElement) {
        await document.exitFullscreen();
      } else if (els.playerStage.requestFullscreen) {
        await els.playerStage.requestFullscreen();
      } else if (els.playerVideo.webkitEnterFullscreen) {
        els.playerVideo.webkitEnterFullscreen();
      }
    } catch (error) {
      showToast('浏览器不允许进入全屏');
    }
    updatePlayerControlIcons();
    showPlayerControls();
  }

  function onVideoLoadedMetadata() {
    const player = state.player;
    if (!player) return;
    applyPlayerOrientation(player);
    if (player.kind === 'direct' || (player.kind === 'hls' && !player.hls)) {
      const video = els.playerVideo;
      if (player.pendingDirectStart > 0.001) {
        const duration = Number(video.duration);
        const limit = Number.isFinite(duration) && duration > 0
          ? Math.max(0, duration - 0.25)
          : player.pendingDirectStart;
        try {
          video.currentTime = Math.min(player.pendingDirectStart, limit);
        } catch (error) {
          /* 忽略 */
        }
        player.pendingDirectStart = 0;
      }
      if (!(Number(player.totalDuration) > 0)) {
        const duration = Number(video.duration);
        if (Number.isFinite(duration) && duration > 0) player.totalDuration = duration;
      }
      player.busy = false;
      player.canSeek = Number(player.totalDuration) > 0;
      updatePlayerControlIcons();
      updatePlayerTimeline();
      if (player.resumeAfterLoad) {
        attemptPlay(player);
      } else {
        els.playerLoading.hidden = true;
        els.playerStart.hidden = true;
        els.playerBuffering.hidden = true;
        showPlayerControls();
        updatePlayerTimeline();
      }
      syncPlayerQualityControl(player);
    }
  }

  function onVideoDurationChange() {
    const player = state.player;
    if (!player) return;
    if (player.kind === 'direct' && !(Number(player.totalDuration) > 0)) {
      const duration = Number(els.playerVideo.duration);
      if (Number.isFinite(duration) && duration > 0) player.totalDuration = duration;
      player.canSeek = Number(player.totalDuration) > 0;
    }
    updatePlayerTimeline();
  }

  function onVideoPlaying() {
    const player = state.player;
    if (!player) return;
    applyPlayerOrientation(player);
    player.started = true;
    player.busy = false;
    player.resumeAfterLoad = true;
    player.canSeek = Number(player.totalDuration) > 0;
    els.playerLoading.hidden = true;
    els.playerStart.hidden = true;
    els.playerBuffering.hidden = true;
    els.playerError.hidden = true;
    updatePlayerControlIcons();
    updatePlayerTimeline();
    showPlayerControls();
    syncPlayerQualityControl(player);
  }

  function onVideoWaiting() {
    const player = state.player;
    if (!player || !player.started) return;
    if (!els.playerVideo.paused && !els.playerVideo.ended) {
      els.playerBuffering.hidden = false;
      showPlayerControls();
    }
  }

  function onVideoCanPlay() {
    if (state.player) els.playerBuffering.hidden = true;
  }

  function onVideoError() {
    const player = state.player;
    if (!player) return;
    if (player.hls && player.kind === 'hls') return;
    if (player.kind !== 'direct' && !els.playerVideo.currentSrc) return;
    const error = els.playerVideo.error;
    const details = [];
    if (error && error.code) details.push(`浏览器媒体错误代码 ${error.code}`);
    if (error && error.message) details.push(error.message);
    if (player.kind === 'direct') {
      showPlayerError(
        player,
        '浏览器无法直接播放原画',
        `${details.join(' · ') || '浏览器不支持该封装或编码'}。可以改为转码播放。`
      );
    } else {
      showPlayerError(player, '播放失败', details.join(' · ') || '浏览器无法播放该视频');
    }
  }

  function playerKeyboardShortcut(event) {
    const player = state.player;
    if (!player) return false;
    if (event.ctrlKey || event.metaKey || event.altKey) return false;
    const target = event.target;
    const tag = target && target.tagName ? target.tagName : '';
    if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA' || (target && target.isContentEditable)) {
      return false;
    }
    if (event.code === 'Space' || event.key === ' ') {
      if (tag === 'BUTTON') return false;
      if (!els.playerError.hidden || !els.playerStart.hidden || player.busy) return false;
      event.preventDefault();
      togglePlayerPlayback(player);
      return true;
    }
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      if (!player.canSeek || player.busy) return false;
      event.preventDefault();
      const delta = event.key === 'ArrowLeft' ? -5 : 5;
      showPlayerControls();
      void seekPlayerTo(playerDisplayTime(player) + delta);
      return true;
    }
    if (event.key === 'f' || event.key === 'F') {
      event.preventDefault();
      void togglePlayerFullscreen(player);
      return true;
    }
    if (event.key === 'm' || event.key === 'M') {
      event.preventDefault();
      togglePlayerMute(player);
      return true;
    }
    return false;
  }

  // ---- 其他交互 ----

  function syncBodyLock() {
    const deleteOpen = Boolean(els.deleteDialog && els.deleteDialog.open);
    const settingsOpen = Boolean(els.settingsDialog && els.settingsDialog.open);
    const mangaOpen = Boolean(els.mangaReaderDialog && els.mangaReaderDialog.open);
    const organizeOpen = Boolean(els.organizeDialog && els.organizeDialog.open);
    const seriesOpen = Boolean(els.seriesDialog && els.seriesDialog.open);
    const linkSyncOpen = Boolean(els.linkSyncDialog && els.linkSyncDialog.open);
    const locked = deleteOpen
      || settingsOpen
      || mangaOpen
      || organizeOpen
      || seriesOpen
      || linkSyncOpen
      || !els.categoryLayer.hidden
      || !els.detailLayer.hidden
      || !els.statusLayer.hidden
      || !els.playerLayer.hidden;
    document.body.classList.toggle('modal-open', locked);
    const playerOpen = !els.playerLayer.hidden;
    for (const node of [els.topbar, els.main]) {
      if (node) node.inert = locked;
    }
    // 播放器打开时，详情页位于其下方，不应再接收键盘焦点。
    els.detailLayer.inert = playerOpen || !els.statusLayer.hidden || deleteOpen || settingsOpen || linkSyncOpen;
    els.categoryLayer.inert = playerOpen || !els.statusLayer.hidden || !els.detailLayer.hidden || deleteOpen || settingsOpen || linkSyncOpen;
    els.statusLayer.inert = playerOpen || settingsOpen;
  }

  function showToast(message, duration = 3200) {
    if (!message) return;
    window.clearTimeout(state.toastTimer);
    els.toastText.textContent = message;
    els.toast.hidden = false;
    state.toastTimer = window.setTimeout(() => {
      els.toast.hidden = true;
    }, duration);
  }

  function updateSearchUI() {
    const hasQuery = els.searchInput.value.length > 0;
    els.searchBox.classList.toggle('has-query', hasQuery);
    els.searchClear.hidden = !hasQuery;
  }

  function clearSearch() {
    els.searchInput.value = '';
    state.query = '';
    state.mediaPage = 1;
    state.mangaPage = 1;
    updateSearchUI();
    render();
  }

  function isEditable(target) {
    if (!target) return false;
    const tag = target.tagName;
    return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target.isContentEditable;
  }

  function focusTrap(event) {
    if (event.key !== 'Tab') return;
    let container = null;
    if (!els.playerLayer.hidden) container = els.playerStage;
    else if (!els.statusLayer.hidden) container = els.statusSheet;
    else if (!els.categoryLayer.hidden) container = els.categorySheet;
    else if (!els.detailLayer.hidden) container = els.detailSheet;
    if (!container) return;
    const focusables = Array.from(container.querySelectorAll(
      'button:not([disabled]), select:not([disabled]), input:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])'
    )).filter((node) => !node.hidden && node.offsetParent !== null);
    if (focusables.length === 0) return;
    const first = focusables[0];
    const last = focusables[focusables.length - 1];
    if (event.shiftKey) {
      if (document.activeElement === first || document.activeElement === container) {
        event.preventDefault();
        last.focus();
      }
    } else if (document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text);
    }
    return new Promise((resolve, reject) => {
      try {
        const area = document.createElement('textarea');
        area.value = text;
        area.style.position = 'fixed';
        area.style.opacity = '0';
        document.body.appendChild(area);
        area.focus();
        area.select();
        const ok = document.execCommand('copy');
        document.body.removeChild(area);
        if (ok) resolve();
        else reject(new Error('复制失败'));
      } catch (error) {
        reject(error);
      }
    });
  }

  async function refreshManga() {
    if (state.mangaFetchInFlight) return;
    els.refreshBtn.disabled = true;
    els.refreshBtn.classList.add('is-spinning');
    try {
      await loadManga({ force: true });
      if (state.mangaError) showToast(state.mangaError);
      else showToast(`读取完成，共 ${state.mangaItems.length} 本漫画`);
    } finally {
      els.refreshBtn.disabled = false;
      els.refreshBtn.classList.remove('is-spinning');
    }
  }

  async function manualRefresh() {
    if (state.scanRequest) return;
    state.scanRequest = true;
    updateScanUI();
    try {
      const data = await api('/api/scan', {
        method: 'POST',
        body: {},
        timeoutMs: 300000,
      });
      applyScanPayload(data);
      showToast(`读取完成，共 ${data.count} 个视频`);
    } catch (error) {
      showToast(error.message || '读取失败');
    } finally {
      state.scanRequest = false;
      updateScanUI();
    }
  }

  function getUpdateToken() {
    let token = '';
    try {
      token = window.localStorage.getItem('lvideo-update-token') || '';
    } catch (error) {
      /* 隐私模式下可能不可用 */
    }
    if (token) return token;
    const entered = window.prompt('输入更新口令');
    if (entered === null) return '';
    token = entered.trim();
    if (!token) return '';
    try {
      window.localStorage.setItem('lvideo-update-token', token);
    } catch (error) {
      /* 忽略存储失败 */
    }
    return token;
  }

  function clearUpdateToken() {
    try {
      window.localStorage.removeItem('lvideo-update-token');
    } catch (error) {
      /* 忽略 */
    }
  }

  function wait(ms) {
    return new Promise((resolve) => window.setTimeout(resolve, ms));
  }

  async function waitForUpdateRestart(previousStartedAt) {
    await wait(1300);
    const deadline = Date.now() + 60000;
    while (Date.now() < deadline) {
      try {
        const response = await fetch('/api/status', { cache: 'no-store' });
        if (response.ok) {
          const data = await response.json();
          if (!previousStartedAt || data.started_at !== previousStartedAt) {
            window.location.reload();
            return;
          }
        }
      } catch (error) {
        /* 新进程尚未启动 */
      }
      await wait(600);
    }
    showToast('更新已完成，请手动刷新页面', 6000);
  }

  async function runUpdate() {
    if (state.updateBusy) return;
    const token = getUpdateToken();
    if (!token) return;
    const label = els.updateButton.querySelector('.update-label');
    const previousStartedAt = state.status ? state.status.started_at : null;
    state.updateBusy = true;
    els.updateButton.disabled = true;
    els.updateButton.classList.add('is-busy');
    if (label) label.textContent = '更新中';
    try {
      const result = await api('/api/update', {
        method: 'POST',
        body: {},
        headers: { 'X-Update-Token': token },
        timeoutMs: 300000,
      });
      if (result && result.updated) {
        showToast(result.message || '已更新，正在重启…', 5000);
        await waitForUpdateRestart(previousStartedAt);
      } else {
        showToast((result && result.message) || '已是最新代码', 3500);
      }
    } catch (error) {
      if (error && error.status === 403) clearUpdateToken();
      showToast((error && error.message) || '更新失败，请稍后重试', 5000);
    } finally {
      state.updateBusy = false;
      els.updateButton.disabled = false;
      els.updateButton.classList.remove('is-busy');
      if (label) label.textContent = '更新';
    }
  }

  // ---- 事件绑定 ----

  function bindEvents() {
    els.gpuPill.addEventListener('click', (event) => openStatus(event.currentTarget));
    els.updateButton.addEventListener('click', () => void runUpdate());
    els.settingsButton.addEventListener('click', (event) => void openSettings(event.currentTarget));
    els.settingsClose.addEventListener('click', () => closeSettings());
    els.settingsDone.addEventListener('click', () => closeSettings());
    els.settingsSave.addEventListener('click', () => void saveSettings());
    els.settingsAutoTr.addEventListener('click', () => void runAutoDetect('transmission'));
    els.settingsAutoQb.addEventListener('click', () => void runAutoDetect('qbittorrent'));
    els.settingsAutoMdc.addEventListener('click', () => void runAutoDetect('mdc'));
    els.settingsTestTr.addEventListener('click', () => void runSettingsTest('transmission'));
    els.settingsTestQb.addEventListener('click', () => void runSettingsTest('qbittorrent'));
    els.settingsTestMdc.addEventListener('click', () => void runSettingsTest('mdc'));
    els.settingsForm.addEventListener('input', onSettingsEdited);
    els.settingsForm.addEventListener('change', onSettingsEdited);
    els.settingsDialog.addEventListener('cancel', (event) => {
      if (!state.settingsDirty) return;
      event.preventDefault();
      if (window.confirm('有未保存的设置，确定关闭？')) {
        state.settingsDirty = false;
        els.settingsDialog.close();
      }
    });
    els.settingsDialog.addEventListener('close', () => {
      const returnFocus = state.settingsReturnFocus;
      state.settingsReturnFocus = null;
      state.settingsDirty = false;
      syncBodyLock();
      if (returnFocus && returnFocus.isConnected) {
        window.requestAnimationFrame(() => returnFocus.focus({ preventScroll: true }));
      }
    });
    els.settingsDialog.addEventListener('click', (event) => {
      if (event.target === els.settingsDialog) closeSettings();
    });
    els.mediaSwitch.addEventListener('click', (event) => {
      const button = event.target.closest('.media-switch-btn');
      if (button) switchMediaType(button.dataset.mediaType);
    });
    els.mangaClearSearchBtn.addEventListener('click', () => {
      clearSearch();
      els.searchInput.focus();
    });
    els.mangaGrid.addEventListener('click', (event) => {
      const card = event.target.closest('.manga-card');
      if (card) void openMangaReader(card.dataset.mangaId, card);
    });
    els.mangaReaderClose.addEventListener('click', closeMangaReader);
    els.mangaReaderDialog.addEventListener('click', (event) => {
      if (event.target === els.mangaReaderDialog) closeMangaReader();
    });
    els.mangaReaderDialog.addEventListener('close', () => {
      state.mangaReaderRequest += 1;
      state.mangaReader = null;
      els.mangaPages.replaceChildren();
      syncBodyLock();
    });
    els.seriesClose.addEventListener('click', () => closeSeriesDialog());
    els.seriesDialog.addEventListener('click', (event) => {
      if (event.target === els.seriesDialog) closeSeriesDialog();
    });
    els.seriesDialog.addEventListener('close', () => {
      state.seriesKey = null;
      state.seriesTrigger = null;
      syncBodyLock();
    });
    els.seriesPlayAll.addEventListener('click', () => {
      if (state.seriesKey) startSeriesPlayback(state.seriesKey, 0);
    });
    els.seriesEpisodes.addEventListener('click', (event) => {
      const key = state.seriesKey;
      const detail = event.target.closest('.series-episode-detail');
      if (detail) {
        event.preventDefault();
        closeSeriesDialog({ restoreFocus: false });
        openDetail(detail.dataset.itemId, null);
        return;
      }
      const play = event.target.closest('.series-episode-play');
      if (play && key) {
        event.preventDefault();
        const group = animeSeriesMap().get(key);
        const index = group
          ? group.episodes.findIndex((item) => item.id === play.dataset.itemId)
          : -1;
        if (index >= 0) startSeriesPlayback(key, index);
      }
    });
    els.organizeButton.addEventListener('click', openOrganizeDialog);
    els.organizeClose.addEventListener('click', () => closeOrganizeDialog());
    els.organizePreview.addEventListener('click', () => void loadOrganizePreview());
    els.organizeRun.addEventListener('click', () => void runOrganize());
    els.organizeDialog.addEventListener('click', (event) => {
      if (event.target === els.organizeDialog) {
        closeOrganizeDialog();
        return;
      }
      const tab = event.target.closest('.organize-tab');
      if (tab) setOrganizeKind(tab.dataset.organizeKind);
    });
    els.organizeDialog.addEventListener('close', () => {
      state.organizeRequest += 1;
      state.organizePreview = null;
      syncBodyLock();
    });
    if (els.linkSyncBanner) {
      els.linkSyncBanner.addEventListener('click', (event) => openLinkSyncDialog(event.currentTarget));
    }
    if (els.linkSyncDialog) {
      els.linkSyncClose.addEventListener('click', closeLinkSyncDialog);
      els.linkSyncRefresh.addEventListener('click', () => {
        void loadLinkSyncPending({ showLoading: true });
      });
      els.linkSyncDialog.addEventListener('cancel', (event) => {
        if (state.linkSyncBusyKey) {
          event.preventDefault();
        }
      });
      els.linkSyncDialog.addEventListener('click', (event) => {
        if (event.target === els.linkSyncDialog && !state.linkSyncBusyKey) {
          closeLinkSyncDialog();
        }
      });
      els.linkSyncDialog.addEventListener('close', () => {
        state.linkSyncRequest += 1;
        state.linkSyncBusyKey = null;
        const returnFocus = state.linkSyncReturnFocus;
        state.linkSyncReturnFocus = null;
        syncBodyLock();
        if (returnFocus && returnFocus.isConnected && !returnFocus.hidden && returnFocus.offsetParent !== null) {
          window.requestAnimationFrame(() => returnFocus.focus({ preventScroll: true }));
        }
        void loadLinkSyncSummary({ silent: true });
      });
    }
    els.emptyStatusBtn.addEventListener('click', (event) => openStatus(event.currentTarget));
    els.statusClose.addEventListener('click', closeStatus);
    els.detailClose.addEventListener('click', () => closeDetail());
    els.categoryBack.addEventListener('click', () => popView());
    els.playerClose.addEventListener('click', () => closePlayer());
    els.playerErrorClose.addEventListener('click', () => closePlayer());
    els.playerRetry.addEventListener('click', () => {
      const player = state.player;
      if (!player) return;
      const item = player.item;
      const mode = player.retryMode || player.mode;
      const quality = player.quality;
      const start = player.retryStart || 0;
      closePlayer({ restoreFocus: false });
      openPlayer(item, mode, quality, start);
    });
    els.playerStart.addEventListener('click', () => {
      const player = state.player;
      if (!player) return;
      els.playerStart.hidden = true;
      els.playerLoading.hidden = true;
      attemptPlay(player);
    });

    els.detailLayer.addEventListener('click', (event) => {
      if (event.target === els.detailLayer) closeDetail();
    });
    els.categoryLayer.addEventListener('click', (event) => {
      if (event.target === els.categoryLayer) popView();
    });
    els.statusLayer.addEventListener('click', (event) => {
      if (event.target === els.statusLayer) closeStatus();
    });

    els.mediaGrid.addEventListener('click', handleCardClick);
    els.categoryGrid.addEventListener('click', handleCardClick);
    els.mediaPrev.addEventListener('click', () => {
      if (state.mediaPage <= 1) return;
      state.mediaPage -= 1;
      render();
      scrollToGrid(els.mediaGrid);
    });
    els.mediaNext.addEventListener('click', () => {
      if (state.mediaPage >= state.mediaPageCount) return;
      state.mediaPage += 1;
      render();
      scrollToGrid(els.mediaGrid);
    });
    els.mangaPrev.addEventListener('click', () => {
      if (state.mangaPage <= 1) return;
      state.mangaPage -= 1;
      render();
      scrollToGrid(els.mangaGrid);
    });
    els.mangaNext.addEventListener('click', () => {
      if (state.mangaPage >= state.mangaPageCount) return;
      state.mangaPage += 1;
      render();
      scrollToGrid(els.mangaGrid);
    });

    els.searchInput.addEventListener('input', () => {
      state.query = els.searchInput.value.trim().toLowerCase();
      state.mediaPage = 1;
      state.mangaPage = 1;
      updateSearchUI();
      render();
    });
    els.searchInput.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        clearSearch();
        els.searchInput.blur();
        event.stopPropagation();
      }
    });
    els.searchClear.addEventListener('click', () => {
      clearSearch();
      els.searchInput.focus();
    });
    els.clearSearchBtn.addEventListener('click', () => {
      clearSearch();
      els.searchInput.focus();
    });
    els.sortSelect.addEventListener('change', () => {
      state.sort = els.sortSelect.value;
      storageSet('fnplayer.sort', state.sort);
      state.mediaPage = 1;
      render();
    });
    els.refreshBtn.addEventListener('click', () => {
      if (isMangaMode()) void refreshManga();
      else void manualRefresh();
    });

    els.playPrimary.addEventListener('click', () => startPlaybackFromDetail());
    els.cardMenuPlay.addEventListener('click', () => activateCardMenu('play'));
    els.cardMenuDetail.addEventListener('click', () => activateCardMenu('detail'));
    els.cardMenuDelete.addEventListener('click', () => activateCardMenu('delete'));
    document.addEventListener('click', (event) => {
      if (!state.cardMenu) return;
      if (els.cardMenu.contains(event.target) || event.target.closest('.card-menu-trigger')) return;
      closeCardMenu({ restoreFocus: false });
    });
    window.addEventListener('scroll', () => {
      if (state.cardMenu) positionCardMenu();
    }, true);
    window.addEventListener('resize', () => {
      if (state.cardMenu) closeCardMenu({ restoreFocus: false });
      if (!els.playerInfo.hidden) positionPlayerInfo();
      scheduleGridReflow();
    });
    if (!('IntersectionObserver' in window)) {
      // 老浏览器没有 IntersectionObserver 时，用滚动窗口检查代替。
      let titleScanQueued = false;
      const scanTitles = () => {
        if (titleScanQueued) return;
        titleScanQueued = true;
        window.requestAnimationFrame(() => {
          titleScanQueued = false;
          queueVisibleTitlesFallback();
        });
      };
      window.addEventListener('scroll', scanTitles, { passive: true, capture: true });
      window.addEventListener('resize', scanTitles, { passive: true });
    }
    els.deletePrimary.addEventListener('click', openDeleteForSelected);
    els.deleteDialogCascade.addEventListener('change', () => syncDeleteDialogCopy());
    els.deleteCancel.addEventListener('click', () => closeDeleteDialog());
    els.deleteConfirm.addEventListener('click', () => void confirmDelete());
    els.deleteDialog.addEventListener('cancel', (event) => {
      event.preventDefault();
      if (!state.deleteBusy) closeDeleteDialog();
    });
    els.deleteDialog.addEventListener('click', (event) => {
      if (event.target === els.deleteDialog && !state.deleteBusy) closeDeleteDialog();
    });
    els.deleteDialog.addEventListener('close', () => {
      state.deleteTarget = null;
      state.deleteBusy = false;
      state.deleteReturnFocus = null;
      els.deleteDialogError.hidden = true;
      els.deleteDialogError.textContent = '';
      syncBodyLock();
    });
    els.copyPath.addEventListener('click', async () => {
      try {
        await copyText(els.detailPath.textContent || '');
        showToast('文件路径已复制');
      } catch (error) {
        showToast('复制失败，请手动选择路径');
      }
    });

    els.playerPlayToggle.addEventListener('click', () => {
      const player = state.player;
      if (!player) return;
      togglePlayerPlayback(player);
    });
    els.playerBadges.addEventListener('click', togglePlayerInfo);
    els.playerInfoClose.addEventListener('click', () => setPlayerInfo(false, { restoreFocus: true }));
    els.playerQuality.addEventListener('change', () => {
      const player = state.player;
      if (!player) return;
      if (player.busy) {
        syncPlayerQualityControl(player);
        return;
      }
      void switchPlayerQuality(els.playerQuality.value);
    });
    els.playerMute.addEventListener('click', () => {
      const player = state.player;
      if (!player) return;
      togglePlayerMute(player);
    });
    els.playerFullscreen.addEventListener('click', () => {
      const player = state.player;
      if (!player) return;
      void togglePlayerFullscreen(player);
    });
    els.playerSubtitleBtn.addEventListener('click', () => {
      const player = state.player;
      if (!player) return;
      setPlayerSubtitleMenu(!player.subtitleMenuOpen, { restoreFocus: true });
    });
    els.playerSubtitleDelay.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-subtitle-offset]');
      if (!button) return;
      event.preventDefault();
      const value = button.dataset.subtitleOffset;
      if (value === 'reset') {
        const player = state.player;
        if (!player) return;
        player.subtitleOffset = 0;
        renderPlayerSubtitleMenu(player);
        updatePlayerSubtitleAt(player, playerDisplayTime(player));
        return;
      }
      adjustPlayerSubtitleOffset(Number(value) || 0);
    });
    document.addEventListener('pointerdown', (event) => {
      const player = state.player;
      if (!player || !player.subtitleMenuOpen) return;
      if (els.playerSubtitleControl && els.playerSubtitleControl.contains(event.target)) return;
      setPlayerSubtitleMenu(false);
      if (event.target === els.playerVideo) {
        player.suppressClick = true;
        window.setTimeout(() => {
          if (state.player === player) player.suppressClick = false;
        }, 600);
      }
    });
    els.playerSeek.addEventListener('input', () => {
      const player = state.player;
      if (!player || !player.canSeek) return;
      player.dragging = true;
      const target = Number(els.playerSeek.value) || 0;
      showPlayerControls();
      paintPlayerTimeline(player, target, Math.max(playerBufferedDisplay(player), target));
    });
    els.playerSeek.addEventListener('change', () => {
      const player = state.player;
      if (!player) return;
      const target = Number(els.playerSeek.value) || 0;
      player.dragging = false;
      showPlayerControls();
      void seekPlayerTo(target);
    });
    els.playerControls.addEventListener('pointerenter', () => {
      const player = state.player;
      if (!player) return;
      player.controlsHover = true;
      showPlayerControls();
    });
    els.playerControls.addEventListener('pointerleave', () => {
      const player = state.player;
      if (!player) return;
      player.controlsHover = false;
      schedulePlayerControlsHide();
    });
    els.playerControls.addEventListener('focusin', () => {
      if (state.player) showPlayerControls();
    });
    els.playerControls.addEventListener('focusout', () => {
      window.setTimeout(() => {
        if (state.player) schedulePlayerControlsHide();
      }, 0);
    });
    els.playerStage.addEventListener('pointermove', () => {
      if (state.player) showPlayerControls();
    });
    els.playerStage.addEventListener('pointerdown', () => {
      if (state.player) showPlayerControls();
    });
    els.playerVideo.addEventListener('pointerdown', (event) => {
      const player = state.player;
      if (!player) return;
      const wasHidden = els.playerLayer.classList.contains('controls-hidden');
      if (wasHidden && event.pointerType && event.pointerType !== 'mouse') {
        player.suppressClick = true;
        window.setTimeout(() => {
          if (state.player === player) player.suppressClick = false;
        }, 600);
      }
      showPlayerControls();
      if (!player) return;
      window.clearTimeout(player.longPressTimer);
      player.longPressTimer = window.setTimeout(() => {
        if (state.player !== player) return;
        player.longPressTimer = null;
        beginPlayerFastForward(player);
      }, 450);
    });
    els.playerVideo.addEventListener('pointerup', () => {
      finishPlayerLongPress(state.player);
    });
    els.playerVideo.addEventListener('pointercancel', () => {
      finishPlayerLongPress(state.player);
    });
    els.playerVideo.addEventListener('pointerleave', () => {
      finishPlayerLongPress(state.player);
    });
    els.playerVideo.addEventListener('dblclick', () => {
      const player = state.player;
      if (!player) return;
      finishPlayerLongPress(player);
      if (!els.playerVideo.paused && !els.playerVideo.ended) {
        togglePlayerPlayback(player);
      }
    });
    els.playerVideo.addEventListener('click', () => {
      const player = state.player;
      if (!player) return;
      if (!els.playerInfo.hidden) setPlayerInfo(false);
      if (player.suppressClick) {
        player.suppressClick = false;
        return;
      }
      if (
        player.busy
        || !els.playerStart.hidden
        || !els.playerError.hidden
        || !els.playerLoading.hidden
      ) {
        return;
      }
      togglePlayerPlayback(player);
    });
    els.playerVideo.addEventListener('loadedmetadata', onVideoLoadedMetadata);
    els.playerVideo.addEventListener('resize', () => {
      const player = state.player;
      if (player) applyPlayerOrientation(player);
    });
    els.playerVideo.addEventListener('durationchange', onVideoDurationChange);
    els.playerVideo.addEventListener('timeupdate', () => {
      const player = state.player;
      if (player && !player.dragging) {
        updatePlayerTimeline();
        savePlayerProgress(player);
      }
    });
    els.playerVideo.addEventListener('progress', () => {
      const player = state.player;
      if (player && !player.dragging) updatePlayerTimeline();
    });
    els.playerVideo.addEventListener('playing', onVideoPlaying);
    els.playerVideo.addEventListener('waiting', onVideoWaiting);
    els.playerVideo.addEventListener('canplay', onVideoCanPlay);
    els.playerVideo.addEventListener('play', () => {
      const player = state.player;
      if (!player) return;
      els.playerStart.hidden = true;
      updatePlayerControlIcons();
      showPlayerControls();
    });
    els.playerVideo.addEventListener('pause', () => {
      if (!state.player) return;
      endPlayerFastForward(state.player);
      savePlayerProgress(state.player, { force: true });
      updatePlayerControlIcons();
      showPlayerControls();
    });
    els.playerVideo.addEventListener('ended', () => {
      const player = state.player;
      if (!player) return;
      endPlayerFastForward(player);
      player.resumeAfterLoad = false;
      savePlayerProgress(player, { force: true, finished: true });
      const queue = player.queue;
      if (queue && Array.isArray(queue.items)) {
        const nextIndex = Number(queue.index) + 1;
        if (nextIndex < queue.items.length) {
          const nextItem = queue.items[nextIndex];
          if (nextItem) {
            openPlayer(nextItem, player.mode, player.quality, 0, {
              items: queue.items,
              index: nextIndex,
              key: queue.key,
            });
            return;
          }
        }
        const seriesKey = queue.key;
        closePlayer({ restoreFocus: false });
        if (seriesKey) {
          window.requestAnimationFrame(() => openSeriesView(seriesKey));
        }
        return;
      }
      els.playerBuffering.hidden = true;
      updatePlayerControlIcons();
      showPlayerControls();
    });
    els.playerVideo.addEventListener('volumechange', () => {
      if (state.player) updatePlayerControlIcons();
    });
    els.playerVideo.addEventListener('error', onVideoError);
    document.addEventListener('fullscreenchange', () => {
      if (!state.player) return;
      updatePlayerControlIcons();
      showPlayerControls();
    });

    document.addEventListener('keydown', (event) => {
      if ((els.mangaReaderDialog && els.mangaReaderDialog.open)
        || (els.organizeDialog && els.organizeDialog.open)
        || (els.seriesDialog && els.seriesDialog.open)) {
        return;
      }
      if (els.deleteDialog && els.deleteDialog.open) {
        if (event.key === 'Escape') {
          event.preventDefault();
          if (!state.deleteBusy) closeDeleteDialog();
        }
        return;
      }
      if (state.cardMenu) {
        if (event.key === 'Escape') {
          event.preventDefault();
          closeCardMenu();
          return;
        }
        if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
          event.preventDefault();
          const items = [...els.cardMenu.querySelectorAll('.card-menu-item')];
          const current = items.indexOf(document.activeElement);
          const delta = event.key === 'ArrowDown' ? 1 : -1;
          const next = (current + delta + items.length) % items.length;
          items[next].focus();
          return;
        }
        if (event.key === 'Tab') {
          event.preventDefault();
          closeCardMenu();
          return;
        }
        return;
      }
      if (!els.playerLayer.hidden) {
        if (event.key === 'Escape') {
          event.preventDefault();
          const player = state.player;
          if (player && player.subtitleMenuOpen) {
            setPlayerSubtitleMenu(false, { restoreFocus: true });
            return;
          }
          if (!els.playerInfo.hidden) {
            setPlayerInfo(false, { restoreFocus: true });
            return;
          }
          closePlayer();
          return;
        }
        if (playerKeyboardShortcut(event)) return;
        focusTrap(event);
        return;
      }
      if (event.key === 'Escape') {
        if (!els.statusLayer.hidden) {
          event.preventDefault();
          closeStatus();
          return;
        }
        if (!els.categoryLayer.hidden) {
          event.preventDefault();
          popView();
          return;
        }
        if (!els.detailLayer.hidden) {
          event.preventDefault();
          closeDetail();
          return;
        }
        return;
      }
      const modalOpen = !els.categoryLayer.hidden
        || !els.detailLayer.hidden
        || !els.statusLayer.hidden
        || (els.deleteDialog && els.deleteDialog.open)
        || (els.settingsDialog && els.settingsDialog.open)
        || (els.mangaReaderDialog && els.mangaReaderDialog.open)
        || (els.organizeDialog && els.organizeDialog.open)
        || (els.seriesDialog && els.seriesDialog.open);
      if (
        event.key === '/'
        && !event.ctrlKey && !event.metaKey && !event.altKey
        && !modalOpen
        && !isEditable(document.activeElement)
      ) {
        event.preventDefault();
        els.searchInput.focus();
        els.searchInput.select();
        return;
      }
      focusTrap(event);
    });

    window.addEventListener('pagehide', () => {
      if (state.player) savePlayerProgress(state.player, { force: true, beacon: true });
      if (state.player && state.player.session) stopSession(state.player.session);
    });
  }

  // Expose a few read-only helpers for manual debugging in DevTools.
  window.__FN_PLAYER__ = {
    state,
    refresh: manualRefresh,
    openStatus,
  };
})();
