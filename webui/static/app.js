(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const THEME_KEY = "imagefinder-theme";
  const FOLDER_KEY = "imagefinder-folder";
  const DATE_FORMAT = new Intl.DateTimeFormat("fr-FR", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });

  const state = {
    csrf: "",
    root: "",
    version: "",
    folders: [],
    totals: { images: 0, bytes: 0, folders: 0 },
    currentFolder: "",
    images: [],
    rendered: [],
    filter: "",
    sort: "recent",
    galleryBytes: 0,
    loadToken: 0,
    jobId: null,
    jobStatus: null,
    jobPanelHidden: false,
    jobAutoHide: null,
    pollTimer: null,
    pollFails: 0,
    previewSignature: "",
    view: "grid",
    history: [],
    trashIds: [],
    duplicateGroups: [],
    filterDebounce: null,
    lightboxIndex: -1,
    lastFocused: null,
    emptyMode: "search",
    folderIntent: "navigate",
    renamingFolder: "",
    pagination: { page: 1, pageSize: 50, total: 0, folderTotal: 0, totalPages: 1 },
    cache: { count: 0, bytes: 0 },
    virtual: { rendered: 0, batchSize: 12, sentinelObserver: null },
    selection: { paths: new Set(), mode: "browser", folderName: "" },
    inboxMode: false,
    previewEnabled: true,
    unsplashKeyConfigured: false,
    apiKeys: { unsplash: false, pexels: false, pixabay: false, smithsonian: false, brave: false },
    selectedSources: ["all", "yandex", "commons", "ddg", "openverse", "unsplash"],
  };

  const els = {};

  function cacheElements() {
    els.sidebar = $("#sidebar");
    els.sidebarScrim = $("#sidebarScrim");
    els.sidebarClose = $("#sidebarClose");
    els.menuBtn = $("#menuBtn");
    els.folderList = $("#folderList");
    els.foldersEmpty = $("#foldersEmpty");
    els.folderCount = $("#folderCount");
    els.allCount = $("#allCount");
    els.navAll = $("#navAll");
    els.rootPath = $("#rootPath");
    els.storageLabel = $("#storageLabel");
    els.storageSize = $("#storageSize");
    els.folderSummary = $("#folderSummary");
    els.currentFolderLabel = $("#currentFolderLabel");
    els.themeBtn = $("#themeBtn");
    els.serverStatus = $("#serverStatus");
    els.newFolderBtn = $("#newFolderBtn");
    els.newFolderInline = $("#newFolderInline");
    els.changeRootBtn = $("#changeRootBtn");
    els.searchForm = $("#searchForm");
    els.searchInput = $("#searchInput");
    els.searchBtn = $("#searchBtn");
    els.searchFolder = $("#searchFolder");
    els.searchLimit = $("#searchLimit");
    els.searchSource = $("#sourceTrigger");
    els.sourceMulti = $("#sourceMulti");
    els.sourceList = $("#sourceList");
    els.sourceBadge = $("#sourceBadge");
    els.sourceTriggerText = $("#sourceTriggerText");
    els.sourceCheckboxes = $$("#sourceList input[type=checkbox]");
    els.searchOrientation = $("#searchOrientation");
    els.jobPanel = $("#jobPanel");
    els.jobClose = $("#jobClose");
    els.jobCancel = $("#jobCancel");
    els.jobResume = $("#jobResume");
    els.jobTitle = $("#jobTitle");
    els.jobMessage = $("#jobMessage");
    els.jobCount = $("#jobCount");
    els.jobElapsed = $("#jobElapsed");
    els.jobProgress = $("#jobProgress");
    els.jobLog = $("#jobLog");
    els.jobPreviewPanel = $("#previewPanel");
    els.jobPreviewTitle = $("#previewTitle");
    els.jobPreviewCount = $("#previewCount");
    els.jobPreviewGrid = $("#previewGrid");
    els.galleryTitle = $("#galleryTitle");
    els.gallerySubtitle = $("#gallerySubtitle");
    els.gallery = $("#gallery");
    els.galleryLoading = $("#galleryLoading");
    els.emptyState = $("#emptyState");
    els.emptyTitle = $("#emptyTitle");
    els.emptyText = $("#emptyText");
    els.emptyAction = $("#emptyAction");
    els.imageFilter = $("#imageFilter");
    els.sortSelect = $("#sortSelect");
    els.refreshBtn = $("#refreshBtn");
    els.pageSizeSelect = $("#pageSizeSelect");
    els.paginationBar = $("#paginationBar");
    els.paginationPrev = $("#paginationPrev");
    els.paginationNext = $("#paginationNext");
    els.paginationInfo = $("#paginationInfo");
    els.paginationPage = $("#paginationPage");
    els.paginationTotalPages = $("#paginationTotalPages");
    els.cacheSummary = $("#cacheSummary");
    els.clearCacheBtn = $("#clearCacheBtn");
    els.selectionBar = $("#selectionBar");
    els.selectionCount = $("#selectionCount");
    els.selectionSelectAll = $("#selectionSelectAll");
    els.selectionDownload = $("#selectionDownload");
    els.selectionDelete = $("#selectionDelete");
    els.selectionDestination = $("#selectionDestination");
    els.selectionFolderName = $("#selectionFolderName");
    els.inboxToggle = $("#inboxToggle");
    els.previewToggle = $("#previewToggle");
    els.localPasswordToggle = $("#localPasswordToggle");
    els.videosKeysToggle = $("#videosKeysToggle");
    els.videosKeysBody = $("#videosKeysBody");
    els.videosKeysBadge = $("#videosKeysBadge");
    els.videosKeysStatus = $("#videosKeysStatus");
    els.pexelsKey = $("#pexelsKey");
    els.pexelsKeySave = $("#pexelsKeySave");
    els.pixabayKey = $("#pixabayKey");
    els.pixabayKeySave = $("#pixabayKeySave");
    els.sessionSelect = $("#sessionSelect");
    els.unsplashKeyField = $("#unsplashKeyField");
    els.unsplashKeyToggle = $("#unsplashKeyToggle");
    els.unsplashKey = $("#unsplashKey");
    els.unsplashKeySave = $("#unsplashKeySave");
    els.unsplashKeyStatus = $("#unsplashKeyStatus");
    els.unsplashKeyBadge = $("#unsplashKeyBadge");
    els.moveBar = $("#moveBar");
    els.moveCount = $("#moveCount");
    els.moveFolderName = $("#moveFolderName");
    els.moveDownload = $("#moveDownload");
    els.folderDialog = $("#folderDialog");
    els.folderForm = $("#folderForm");
    els.folderName = $("#folderName");
    els.folderError = $("#folderError");
    els.folderSubmit = $("#folderSubmit");
    els.folderDialogTitle = $("#folderDialogTitle");
    els.folderDialogHint = $("#folderDialogHint");
    els.rootDialog = $("#rootDialog");
    els.rootForm = $("#rootForm");
    els.rootPathInput = $("#rootPathInput");
    els.rootError = $("#rootError");
    els.rootSubmit = $("#rootSubmit");
    els.rootBrowseBtn = $("#rootBrowseBtn");
    els.confirmDialog = $("#confirmDialog");
    els.confirmTitle = $("#confirmTitle");
    els.confirmMessage = $("#confirmMessage");
    els.confirmOk = $("#confirmOk");
    els.confirmCancel = $("#confirmCancel");
    els.lightbox = $("#lightbox");
    els.lightboxImage = $("#lightboxImage");
    els.lightboxTitle = $("#lightboxTitle");
    els.lightboxMeta = $("#lightboxMeta");
    els.lightboxPath = $("#lightboxPath");
    els.lightboxSource = $("#lightboxSource");
    els.lightboxDownload = $("#lightboxDownload");
    els.lightboxDelete = $("#lightboxDelete");
    els.lightboxClose = $("#lightboxClose");
    els.lightboxPrev = $("#lightboxPrev");
    els.lightboxNext = $("#lightboxNext");
    els.toasts = $("#toasts");
    els.historyBar = $("#historyBar");
    els.historyItems = $("#historyItems");
    els.historyClear = $("#historyClear");
    els.reloadSearchBtn = $("#reloadSearchBtn");
    els.duplicatesBtn = $("#duplicatesBtn");
    els.viewGridBtn = $("#viewGridBtn");
    els.viewListBtn = $("#viewListBtn");
    els.selectionRename = $("#selectionRename");
    els.tidyInboxBtn = $("#tidyInboxBtn");
    els.trashBtn = $("#trashBtn");
    els.trashBadge = $("#trashBadge");
    els.trashDialog = $("#trashDialog");
    els.trashList = $("#trashList");
    els.trashHint = $("#trashHint");
    els.trashEmpty = $("#trashEmpty");
    els.duplicatesDialog = $("#duplicatesDialog");
    els.duplicatesList = $("#duplicatesList");
    els.duplicatesHint = $("#duplicatesHint");
    els.duplicatesTrash = $("#duplicatesTrash");
    els.renameDialog = $("#renameDialog");
    els.renameForm = $("#renameForm");
    els.renameBase = $("#renameBase");
    els.renameError = $("#renameError");
    els.renameSubmit = $("#renameSubmit");
    els.lightboxTitleInput = $("#lightboxTitleInput");
    els.lightboxTitleSave = $("#lightboxTitleSave");
    els.feedbackUp = $("#feedbackUp");
    els.feedbackDown = $("#feedbackDown");
  }

  /* ------------------------------------------------------------
     Utilitaires
     ------------------------------------------------------------ */

  const ESCAPES = {
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  };

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ESCAPES[char]);
  }

  function icon(name, className = "") {
    return `<svg class="icon ${className}" aria-hidden="true"><use href="#icon-${name}"></use></svg>`;
  }

  function formatBytes(value) {
    const bytes = Number(value) || 0;
    if (bytes <= 0) return "0 o";
    const units = ["o", "Ko", "Mo", "Go", "To"];
    const index = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
    const amount = bytes / Math.pow(1024, index);
    const digits = index === 0 ? 0 : amount >= 100 ? 0 : amount >= 10 ? 1 : 2;
    return `${amount.toLocaleString("fr-FR", { maximumFractionDigits: digits })} ${units[index]}`;
  }

  function formatElapsed(seconds) {
    const total = Math.max(0, Math.round(Number(seconds) || 0));
    if (total < 60) return `${total} s`;
    const minutes = Math.floor(total / 60);
    const rest = total % 60;
    return `${minutes} min ${String(rest).padStart(2, "0")} s`;
  }

  function formaterDuree(minutes) {
    const valeur = Number(minutes) || 0;
    if (valeur < 60) return `${valeur} minutes`;
    if (valeur < 1440) {
      const heures = Math.round(valeur / 60);
      return `${heures} heure${heures > 1 ? "s" : ""}`;
    }
    const jours = Math.round(valeur / 1440);
    return `${jours} jour${jours > 1 ? "s" : ""}`;
  }

  function formatDate(timestamp) {
    if (!timestamp) return "";
    try {
      return DATE_FORMAT.format(new Date(Number(timestamp) * 1000));
    } catch {
      return "";
    }
  }

  function plural(count, singular, pluralForm) {
    return `${count.toLocaleString("fr-FR")} ${count > 1 ? pluralForm : singular}`;
  }

  function thumbUrl(path, width = 480, version = 0) {
    const params = new URLSearchParams({ path, w: String(width), v: String(version || 0) });
    return `/api/thumb?${params.toString()}`;
  }

  function downloadUrl(path) {
    return `/api/download?path=${encodeURIComponent(path)}`;
  }

  function setConnection(online) {
    if (!els.serverStatus) return;
    els.serverStatus.classList.toggle("offline", !online);
    const label = els.serverStatus.querySelector(".status-text");
    if (label) label.textContent = online ? "En ligne" : "Hors ligne";
    els.serverStatus.title = online ? "Serveur connecté" : "Serveur injoignable";
  }

  async function api(path, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = new Headers(options.headers || {});
    let body = options.body;
    if (method !== "GET" && state.csrf) {
      headers.set("X-CSRF-Token", state.csrf);
    }
    if (body && !(body instanceof FormData) && typeof body !== "string") {
      headers.set("Content-Type", "application/json");
      body = JSON.stringify(body);
    }

    let response;
    try {
      response = await fetch(path, {
        ...options,
        method,
        headers,
        body,
        credentials: "same-origin",
      });
    } catch (error) {
      setConnection(false);
      throw new Error("Impossible de joindre le serveur.");
    }

    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }

    if (!response.ok) {
      if (response.status === 401) {
        throw new Error("Authentification requise.");
      }
      throw new Error(data?.error || `Erreur ${response.status}`);
    }
    setConnection(true);
    return data;
  }

  function showToast(message, type = "success", duration = 4400, action = null) {
    const icons = {
      success: "check",
      error: "alert",
      info: "info",
      search: "sparkles",
    };
    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    toast.innerHTML = `
      <span class="toast-icon">${icon(icons[type] || "info")}</span>
      <span class="toast-body">${escapeHtml(message)}</span>`;
    if (action && action.label) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "toast-action";
      button.textContent = action.label;
      button.addEventListener("click", (event) => {
        event.stopPropagation();
        remove();
        action.onClick?.();
      });
      toast.appendChild(button);
    }
    els.toasts.appendChild(toast);
    while (els.toasts.children.length > 4) {
      els.toasts.firstElementChild?.remove();
    }
    const remove = () => {
      if (!toast.isConnected) return;
      toast.classList.add("leaving");
      window.setTimeout(() => toast.remove(), 240);
    };
    const timer = window.setTimeout(remove, duration);
    toast.addEventListener("mouseenter", () => window.clearTimeout(timer), { once: true });
    toast.addEventListener("click", remove);
  }

  /* ------------------------------------------------------------
     Thème & menu mobile
     ------------------------------------------------------------ */

  function initTheme() {
    let theme = null;
    try {
      theme = localStorage.getItem(THEME_KEY);
    } catch {
      theme = null;
    }
    if (theme !== "light" && theme !== "dark") {
      theme = window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
    }
    document.documentElement.dataset.theme = theme;
  }

  function toggleTheme() {
    const current = document.documentElement.dataset.theme || "dark";
    const next = current === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem(THEME_KEY, next);
    } catch {
      /* stockage indisponible */
    }
  }

  function setSidebar(open) {
    document.body.classList.toggle("sidebar-open", open);
    if (els.sidebarScrim) els.sidebarScrim.hidden = !open;
  }

  /* ------------------------------------------------------------
     État & dossiers
     ------------------------------------------------------------ */

  function applyState(data) {
    state.csrf = data.csrf || state.csrf;
    state.root = data.root || "";
    state.version = data.version || "";
    state.folders = Array.isArray(data.folders) ? data.folders : [];
    state.totals = data.totals || { images: 0, bytes: 0, folders: 0 };

    els.rootPath.textContent = state.root || "—";
    els.rootPath.title = state.root || "";
    els.allCount.textContent = Number(state.totals.images || 0).toLocaleString("fr-FR");
    els.folderCount.textContent = String(state.totals.folders || 0);
    els.storageLabel.textContent = plural(Number(state.totals.images || 0), "image", "images");
    els.storageSize.textContent = formatBytes(state.totals.bytes);
    els.folderSummary.textContent = plural(Number(state.totals.folders || 0), "dossier", "dossiers");

    // Le cache doit être mis à jour AVANT d'être affiché (sinon on montre l'ancienne valeur)
    if (data.cache) {
      state.cache = {
        count: Number(data.cache.count || 0),
        bytes: Number(data.cache.bytes || 0),
      };
    }
    els.cacheSummary.textContent = `Cache : ${formatBytes(state.cache.bytes)} (${state.cache.count})`;

    if (data.inbox_mode !== undefined) {
      state.inboxMode = Boolean(data.inbox_mode);
      if (els.inboxToggle) els.inboxToggle.checked = state.inboxMode;
    }

    if (data.preview_enabled !== undefined) {
      state.previewEnabled = Boolean(data.preview_enabled);
      if (els.previewToggle) els.previewToggle.checked = state.previewEnabled;
    }

    if (data.local_password !== undefined) {
      state.localPassword = Boolean(data.local_password);
      if (els.videosKeysToggle) {
      els.videosKeysToggle.addEventListener("click", () => {
        const ouvert = els.videosKeysToggle.getAttribute("aria-expanded") === "true";
        els.videosKeysToggle.setAttribute("aria-expanded", String(!ouvert));
        els.videosKeysBody.hidden = ouvert;
      });
    }

    // cles API des sources video : enregistrement immediat
    [
      ["pexels", els.pexelsKey, els.pexelsKeySave],
      ["pixabay", els.pixabayKey, els.pixabayKeySave],
    ].forEach(([fournisseur, champ, bouton]) => {
      if (!champ || !bouton) return;
      bouton.addEventListener("click", async () => {
        const cle = champ.value.trim();
        try {
          const donnees = await api("/api/config/api-key", {
            method: "POST",
            body: { provider: fournisseur, key: cle },
          });
          champ.value = "";
          if (els.videosKeysStatus) {
            els.videosKeysStatus.textContent = donnees.configured
              ? `Cle ${fournisseur} enregistree`
              : `Cle ${fournisseur} effacee`;
          }
          showToast(
            donnees.configured
              ? `Cle ${fournisseur} enregistree : les videos ${fournisseur} sont actives`
              : `Cle ${fournisseur} effacee`,
            "info",
            5000
          );
        } catch (error) {
          showToast(error.message, "error", 6000);
        }
      });
    });

    if (els.localPasswordToggle) {
        els.localPasswordToggle.checked = state.localPassword;
      }
    }

    if (data.session_minutes !== undefined) {
      state.sessionMinutes = Number(data.session_minutes);
      if (els.sessionSelect) {
        const valeur = String(state.sessionMinutes);
        if (![...els.sessionSelect.options].some((o) => o.value === valeur)) {
          els.sessionSelect.add(new Option(`${state.sessionMinutes} minutes`, valeur));
        }
        els.sessionSelect.value = valeur;
      }
    }

    if (data.api_keys_configured && typeof data.api_keys_configured === "object") {
      state.apiKeys = { ...state.apiKeys, ...data.api_keys_configured };
    }
    if (data.unsplash_key_configured !== undefined) {
      state.apiKeys.unsplash = Boolean(data.unsplash_key_configured);
    }
    state.unsplashKeyConfigured = Boolean(state.apiKeys.unsplash);
    if (els.unsplashKeyStatus) {
      els.unsplashKeyStatus.textContent = state.unsplashKeyConfigured
        ? "Cle Unsplash configuree"
        : "Cle Unsplash non configuree";
    }
    if (els.unsplashKeyBadge) {
      els.unsplashKeyBadge.textContent = state.unsplashKeyConfigured ? "Configuree" : "";
    }

    if (data.pagination) {
      state.pagination = {
        page: Number(data.pagination.page || 1),
        pageSize: Number(data.pagination.page_size || 50),
        total: Number(data.pagination.total || 0),
        totalPages: Number(data.pagination.total_pages || 1),
      };
    }

    if (state.currentFolder && !state.folders.some((folder) => folder.name === state.currentFolder)) {
      state.currentFolder = "";
    }

    const trashCount = Number(data.trash_count || 0);
    if (els.trashBadge) {
      els.trashBadge.textContent = String(trashCount);
      els.trashBadge.hidden = trashCount === 0;
    }
    if (els.tidyInboxBtn) {
      const inboxName = library_inbox_name(data);
      els.tidyInboxBtn.hidden = !state.folders.some((folder) => folder.name === inboxName);
    }

    renderFolders();
    renderSearchFolders();
    updateActiveFolder();
  }

  function library_inbox_name(data) {
    return (data && data.inbox_folder) || "inbox";
  }

  function renderFolders() {
    if (!els.folderList) return;
    els.folderList.innerHTML = state.folders
      .map((folder) => {
        const active = folder.name === state.currentFolder ? " active" : "";
        const visual = folder.cover
          ? `<img class="folder-thumb" src="${thumbUrl(folder.cover, 96, folder.updated)}" alt="" loading="lazy">`
          : `<span class="folder-icon">${icon("folder")}</span>`;
        return `
          <div class="folder-item${active}" role="button" tabindex="0" data-folder="${escapeHtml(folder.name)}" title="${escapeHtml(folder.name)}">
            ${visual}
            <span class="folder-name">${escapeHtml(folder.name)}</span>
            <span class="folder-count">${Number(folder.count || 0).toLocaleString("fr-FR")}</span>
            <button class="folder-zip" type="button" data-folder="${escapeHtml(folder.name)}" title="Telecharger le dossier en .zip" aria-label="Telecharger ${escapeHtml(folder.name)} en zip">
              ${icon("download")}
            </button>
            <button class="folder-rename" type="button" data-folder="${escapeHtml(folder.name)}" title="Renommer le dossier" aria-label="Renommer le dossier ${escapeHtml(folder.name)}">
              ${icon("edit")}
            </button>
            <button class="folder-delete" type="button" data-folder="${escapeHtml(folder.name)}" title="Supprimer le dossier" aria-label="Supprimer le dossier ${escapeHtml(folder.name)}">
              ${icon("trash")}
            </button>
          </div>`;
      })
      .join("");
    els.foldersEmpty.hidden = state.folders.length > 0;
  }

  function renderSearchFolders() {
    if (!els.searchFolder) return;
    const previous = els.searchFolder.value;
    const options = ['<option value="">Automatique (dossier = sujet recherche)</option>'];
    for (const folder of state.folders) {
      options.push(
        `<option value="${escapeHtml(folder.name)}">${escapeHtml(folder.name)} (${folder.count})</option>`
      );
    }
    els.searchFolder.innerHTML = options.join("");
    if (state.folders.some((folder) => folder.name === previous) || previous === "") {
      els.searchFolder.value = previous;
    } else {
      els.searchFolder.value = "";
    }
  }

  function currentFolderQuery() {
    const folder = state.folders.find((item) => item.name === state.currentFolder);
    return folder && folder.query ? String(folder.query) : "";
  }

  function updateReloadSearchButton() {
    if (!els.reloadSearchBtn) return;
    const query = currentFolderQuery();
    els.reloadSearchBtn.hidden = !query;
    els.reloadSearchBtn.title = query
      ? `Relancer la recherche « ${query} » dans ce dossier`
      : "Relancer la recherche de ce dossier";
  }

  function reloadFolderSearch() {
    const query = currentFolderQuery();
    if (!query) return;
    els.searchInput.value = query;
    els.searchFolder.value = state.currentFolder;
    startSearch();
  }

  function updateActiveFolder() {
    const folder = state.currentFolder;
    els.navAll.classList.toggle("active", !folder);
    $$(".folder-item", els.folderList).forEach((item) => {
      item.classList.toggle("active", item.dataset.folder === folder);
    });
    els.currentFolderLabel.textContent = folder || "Toutes les images";
    els.galleryTitle.textContent = folder || "Toutes les images";
    document.title = folder ? `${folder} — Image Finder` : "Image Finder — bibliothèque visuelle";
    updateReloadSearchButton();
  }

  async function selectFolder(folder, { scroll = false } = {}) {
    state.currentFolder = folder || "";
    state.filter = "";
    state.pagination.page = 1;
    if (els.imageFilter) els.imageFilter.value = "";
    try {
      localStorage.setItem(FOLDER_KEY, state.currentFolder);
    } catch {
      /* stockage indisponible */
    }
    updateActiveFolder();
    // La destination de recherche n'est pas synchronisee avec le dossier affiche :
    // par defaut elle reste sur "Automatique" (dossier deduit de la recherche).
    setSidebar(false);
    if (scroll) {
      $(".gallery-section")?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    await loadImages();
  }

  async function loadState() {
    const data = await api("/api/state");
    applyState(data);
    return data;
  }

  async function refreshData({ scroll = false } = {}) {
    try {
      const data = await loadState();
      if (
        state.currentFolder &&
        !data.folders.some((folder) => folder.name === state.currentFolder)
      ) {
        state.currentFolder = "";
      }
      applyState(data);
      if (scroll) {
        $(".gallery-section")?.scrollIntoView({ behavior: "smooth", block: "start" });
      }
      await loadImages();
    } catch (error) {
      showToast(error.message, "error");
    }
  }

  function showGalleryLoading() {
    els.emptyState.hidden = true;
    els.gallery.hidden = true;
    els.galleryLoading.hidden = false;
    if (!els.galleryLoading.childElementCount) {
      els.galleryLoading.innerHTML = Array.from(
        { length: 8 },
        () => '<div class="skeleton-card"></div>'
      ).join("");
    }
  }

  async function loadImages() {
    const token = ++state.loadToken;
    const folder = state.currentFolder;
    showGalleryLoading();
    try {
      const params = new URLSearchParams();
      if (folder) params.set("folder", folder);
      params.set("page", String(state.pagination.page));
      params.set("page_size", String(state.pagination.pageSize));
      params.set("sort", state.sort || "recent");
      if (state.filter.trim()) params.set("q", state.filter.trim());
      const data = await api(`/api/images?${params.toString()}`);
      if (token !== state.loadToken) return;
      state.images = Array.isArray(data.images) ? data.images : [];
      state.pagination.total = Number(data.total || 0);
      state.pagination.folderTotal = Number(data.folder_total ?? data.total ?? 0);
      state.pagination.totalPages = Number(data.total_pages || 1);
      state.pagination.page = Number(data.page || 1);
      state.pagination.pageSize = Number(data.page_size || 50);
      state.galleryBytes = Number(data.bytes || 0);
      els.galleryLoading.hidden = true;
      // Rien trouvé avec un filtre actif : afficher l'état "aucun résultat"
      if (!state.images.length && state.filter.trim()) {
        showEmptyState(
          "Aucune image ne correspond",
          `Aucun résultat pour « ${state.filter.trim()} ». Essayez un autre mot-clé.`,
          "Effacer le filtre",
          "filter"
        );
        els.gallery.innerHTML = "";
        els.gallery.hidden = true;
        els.gallerySubtitle.textContent = gallerySubtitle(0, 0);
        renderPagination();
        setConnection(true);
        return;
      }
      renderGallery();
      renderPagination();
      setConnection(true);
    } catch (error) {
      if (token !== state.loadToken) return;
      els.galleryLoading.hidden = true;
      state.images = [];
      state.rendered = [];
      state.galleryBytes = 0;
      state.pagination.total = 0;
      state.pagination.totalPages = 1;
      renderGallery(error.message);
      showToast(error.message, "error");
    }
  }

  function gallerySubtitle(filteredCount, filteredBytes) {
    const total = Number(state.pagination.folderTotal || state.images.length || 0);
    if (!total && !filteredCount) {
      return state.currentFolder
        ? "Ce dossier ne contient encore aucune image."
        : "Votre bibliothèque, en un coup d'œil.";
    }
    const parts = [];
    if (state.filter.trim() && filteredCount !== total) {
      parts.push(
        `${filteredCount.toLocaleString("fr-FR")} sur ${total.toLocaleString("fr-FR")} images`
      );
    } else {
      parts.push(plural(filteredCount, "image", "images"));
    }
    parts.push(formatBytes(filteredBytes));
    if (state.currentFolder) parts.push("dossier sélectionné");
    return parts.join(" · ");
  }

  function renderGallery(errorMessage = "") {
    state.selection.paths.clear();
    updateSelectionBar();
    // Le filtre et le tri sont appliqués par le serveur : la liste reçue est déjà
    // la bonne page des bonnes images.
    const list = state.images.slice();

    state.rendered = list;
    const filteredBytes = list.reduce((sum, item) => sum + (Number(item.size) || 0), 0);
    els.galleryTitle.textContent = state.currentFolder || "Toutes les images";
    els.gallerySubtitle.textContent = gallerySubtitle(list.length, filteredBytes);

    if (errorMessage) {
      showEmptyState(
        "Galerie indisponible",
        errorMessage,
        "Réessayer",
        "retry"
      );
      els.gallery.innerHTML = "";
      return;
    }

    if (!state.images.length) {
      if (state.currentFolder) {
        showEmptyState(
          "Ce dossier est vide",
          "Lancez une recherche pour y télécharger des images, ou choisissez un autre dossier.",
          "Chercher des images",
          "search"
        );
      } else {
        showEmptyState(
          "Votre bibliothèque est vide",
          "Lancez une première recherche : les images seront téléchargées et rangées automatiquement.",
          "Chercher des images",
          "search"
        );
      }
      els.gallery.innerHTML = "";
      return;
    }

    if (!list.length) {
      showEmptyState(
        "Aucune image ne correspond",
        `Aucun résultat pour « ${state.filter.trim()} ». Essayez un autre mot-clé.`,
        "Effacer le filtre",
        "filter"
      );
      els.gallery.innerHTML = "";
      return;
    }

    els.emptyState.hidden = true;
    els.gallery.hidden = false;
    state.virtual.rendered = 0;
    els.gallery.innerHTML = `<div class="gallery-sentinel" id="virtualSentinel"></div>`;
    renderVirtualBatch();
    renderPagination();
  }

  function renderVirtualBatch() {
    const list = state.rendered;
    if (!list.length) return;

    const start = state.virtual.rendered;
    const end = Math.min(start + state.virtual.batchSize, list.length);
    if (start >= end) {
      // Plus rien à rendre, masquer le sentinelle
      const sentinel = $("#virtualSentinel");
      if (sentinel) sentinel.hidden = true;
      return;
    }

    const batch = list.slice(start, end);
    const container = els.gallery;
    const fragment = document.createDocumentFragment();

    batch.forEach((item, index) => {
      const title = item.title && item.title !== "Sans titre" ? item.title : item.name;
      const dimensions = item.width && item.height ? `${item.width} × ${item.height}` : "dimensions inconnues";
      const meta = [dimensions, formatBytes(item.size), formatDate(item.mtime)].filter(Boolean).join(" · ");
      const folderBadge = item.folder
        ? `<span class="card-folder" title="${escapeHtml(item.folder)}">${escapeHtml(item.folder)}</span>`
        : "";
      const article = document.createElement("article");
      article.className = "card";
      article.setAttribute("data-path", escapeHtml(item.path));
      article.style.setProperty("--i", String(Math.min(start + index, 20)));
      article.innerHTML = `
        <label class="card-checkbox-wrap">
          <input type="checkbox" class="card-checkbox" data-path="${escapeHtml(item.path)}" ${state.selection.paths.has(item.path) ? "checked" : ""}>
          <svg class="icon check-icon"><use href="#icon-check"/></svg>
        </label>
        <div class="card-media">
          <img class="lazy-thumb progressive-img" data-src="${thumbUrl(item.path, 480, item.mtime)}" alt="${escapeHtml(title)}" decoding="async">
          <div class="card-actions">
            <button class="card-action" type="button" data-action="view" title="Agrandir">${icon("expand")}</button>
            <a class="card-action" href="${downloadUrl(item.path)}" download title="Télécharger">${icon("download")}</a>
            <button class="card-action danger" type="button" data-action="delete" title="Supprimer">${icon("trash")}</button>
          </div>
        </div>
        <div class="card-body">
          <div class="card-info">
            <div class="card-name" title="${escapeHtml(title)}">${escapeHtml(title)}</div>
            <div class="card-meta" title="${escapeHtml(item.name)}">${escapeHtml(meta)}</div>
          </div>
          ${folderBadge}
        </div>`;
      fragment.appendChild(article);
    });

    const sentinel = $("#virtualSentinel");
    container.insertBefore(fragment, sentinel);
    state.virtual.rendered = end;
    observeLazyImages();
    observeVirtualSentinel();
  }

  function initVirtualScroll() {
    if (!window.IntersectionObserver) {
      renderVirtualBatch(); // fallback: tout d'un coup
      return;
    }
    state.virtual.sentinelObserver = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            renderVirtualBatch();
          }
        }
      },
      { rootMargin: "300px", threshold: 0 }
    );
  }

  function observeVirtualSentinel() {
    const sentinel = $("#virtualSentinel");
    if (sentinel && state.virtual.sentinelObserver) {
      state.virtual.sentinelObserver.observe(sentinel);
    }
  }

  function renderPagination() {
    const total = state.pagination.total;
    const totalPages = state.pagination.totalPages;
    const page = state.pagination.page;

    if (total === 0 || totalPages <= 1) {
      els.paginationBar.hidden = true;
      return;
    }

    els.paginationBar.hidden = false;
    els.paginationPage.textContent = String(page);
    els.paginationTotalPages.textContent = String(totalPages);
    els.paginationPrev.disabled = page <= 1;
    els.paginationNext.disabled = page >= totalPages;
  }

  function updateSelectionBar() {
    const count = state.selection.paths.size;
    if (count > 0) {
      els.selectionBar.hidden = false;
      els.selectionCount.textContent = plural(count, "image", "images");
      els.selectionSelectAll.textContent = count === state.rendered.length ? "Tout désélectionner" : "Tout sélectionner";
    } else {
      els.selectionBar.hidden = true;
    }
    updateMoveBar();
  }

  function updateMoveBar() {
    const count = state.selection.paths.size;
    if (state.inboxMode && count > 0) {
      els.moveBar.hidden = false;
      els.moveCount.textContent = plural(count, "image", "images");
    } else {
      els.moveBar.hidden = true;
    }
  }

  function toggleSelectAll() {
    const allPaths = state.rendered.map((item) => item.path);
    if (state.selection.paths.size === allPaths.length) {
      state.selection.paths.clear();
    } else {
      allPaths.forEach((p) => state.selection.paths.add(p));
    }
    // Mettre à jour les checkboxes visibles
    $$(".card-checkbox").forEach((cb) => {
      cb.checked = state.selection.paths.has(cb.dataset.path);
    });
    updateSelectionBar();
  }

  async function downloadSelection() {
    const paths = Array.from(state.selection.paths);
    if (!paths.length) return;

    const destination = state.selection.mode;
    const folderName = state.selection.folderName.trim() || undefined;

    try {
      const data = await api("/api/download-selection", {
        method: "POST",
        body: { paths, destination, folder_name: folderName },
      });

      if (destination === "folder") {
        showToast(
          `${data.copied} image(s) copiée(s) dans « ${data.subfolder} »`,
          "success",
          5000
        );
        state.selection.paths.clear();
        updateSelectionBar();
        // Le nouveau dossier doit apparaître tout de suite dans la sidebar
        await loadState();
        await loadImages();
      } else {
        // Mode navigateur : lancer les téléchargements un par un
        data.urls.forEach((url, index) => {
          setTimeout(() => {
            const a = document.createElement("a");
            a.href = url;
            a.download = "";
            a.style.display = "none";
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
          }, index * 200);
        });
        showToast(`${data.count} téléchargement(s) lance(s).`, "info", 4000);
        state.selection.paths.clear();
        updateSelectionBar();
      }
    } catch (error) {
      showToast(error.message, "error", 6000);
    }
  }

  async function deleteSelection() {
    const paths = Array.from(state.selection.paths);
    if (!paths.length) return;

    if (
      !window.confirm(
        `Supprimer définitivement ${paths.length} image(s) ? Cette action est irréversible.`
      )
    ) {
      return;
    }

    try {
      const data = await api("/api/delete-selection", {
        method: "POST",
        body: { paths },
      });

      showToast(
        `${data.deleted} image(s) supprimée(s) (${formatBytes(data.freed)} libérés).`,
        "success",
        5000
      );
      state.selection.paths.clear();
      updateSelectionBar();
      await loadState();
    } catch (error) {
      showToast(error.message, "error", 6000);
    }
  }

  function showEmptyState(title, text, actionLabel, mode) {
    state.emptyMode = mode;
    els.emptyTitle.textContent = title;
    els.emptyText.textContent = text;
    els.emptyAction.innerHTML = `${icon(mode === "filter" ? "x" : mode === "retry" ? "refresh" : "search")}<span>${escapeHtml(actionLabel)}</span>`;
    els.emptyState.hidden = false;
    els.gallery.hidden = true;
  }

  /* ------------------------------------------------------------
     Recherche & suivi de tâche
     ------------------------------------------------------------ */

  function setSearchBusy(busy) {
    els.searchBtn.disabled = busy;
    els.searchBtn.innerHTML = busy
      ? `${icon("sparkles")}<span>Recherche en cours…</span>`
      : `${icon("sparkles")}<span>Rechercher</span><kbd>⏎</kbd>`;
  }

  async function startSearch() {
    const query = els.searchInput.value.trim();
    if (!query) {
      els.searchInput.focus();
      showToast("Décrivez d'abord ce que vous cherchez.", "info");
      return;
    }
    if (state.jobId && (state.jobStatus === "queued" || state.jobStatus === "running")) {
      showToast("Une recherche est déjà en cours.", "info");
      return;
    }

    setSearchBusy(true);
    try {
      const data = await api("/api/search", {
        method: "POST",
        body: {
          query,
          folder: els.searchFolder.value,
          limit: Number(els.searchLimit.value) || 10,
          source: state.selectedSources,
          orientation: els.searchOrientation.value,
        },
      });
      rememberSearch(query, els.searchFolder.value);
      askNotificationPermission();
      attachJob(data.job);
    } catch (error) {
      setSearchBusy(false);
      showToast(error.message, "error", 5600);
    }
  }

  function attachJob(job) {
    if (!job) return;
    window.clearTimeout(state.jobAutoHide);
    state.jobId = job.id;
    state.jobStatus = job.status;
    state.jobPanelHidden = false;
    state.pollFails = 0;
    els.jobPanel.hidden = false;
    renderJob(job);
    setSearchBusy(job.status === "queued" || job.status === "running");
    els.jobPanel.scrollIntoView({ behavior: "smooth", block: "center" });
    if (job.status === "queued" || job.status === "running") {
      schedulePoll(job.id, 1500);
    }
  }

  function schedulePoll(jobId, delay = 1500) {
    window.clearTimeout(state.pollTimer);
    state.pollTimer = window.setTimeout(() => pollJob(jobId), delay);
  }

  async function pollJob(jobId) {
    if (state.jobId !== jobId) return;
    try {
      const data = await api(`/api/jobs/${encodeURIComponent(jobId)}`);
      if (state.jobId !== jobId) return;
      const job = data.job;
      state.pollFails = 0;
      renderJob(job);
      renderPreview(job.preview || []);
      if (job.status === "done") {
        finishJob(job);
        return;
      }
      if (job.status === "error") {
        failJob(job);
        return;
      }
      if (job.status === "cancelled") {
        finishJob(job);
        return;
      }
      schedulePoll(jobId, 800);
    } catch (error) {
      state.pollFails += 1;
      if (state.pollFails < 4) {
        schedulePoll(jobId, 2000);
      } else {
        failJob({ message: error.message || "Connexion perdue avec le serveur." });
      }
    }
  }

  function renderJob(job) {
    const running = job.status === "queued" || job.status === "running";
    els.jobPanel.classList.toggle("is-done", job.status === "done");
    els.jobPanel.classList.toggle("is-error", job.status === "error");
    if (!state.jobPanelHidden) els.jobPanel.hidden = false;

    let title = "Recherche en cours…";
    if (job.status === "queued") title = "Recherche en attente…";
    if (job.status === "done") title = "Recherche terminée";
    if (job.status === "error") title = "Recherche interrompue";
    if (job.status === "cancelled") title = "Recherche annulée";
    if (job.status === "interrupted") title = "Recherche interrompue";
    els.jobTitle.textContent = title;
    els.jobMessage.textContent = job.error || job.message || "Initialisation…";

    const progress = job.status === "error" ? 100 : Math.max(2, Number(job.progress) || 0);
    els.jobProgress.style.width = `${progress}%`;

    if (job.status === "done") {
      const count = Number(job.result?.count || 0);
      els.jobCount.textContent = count ? plural(count, "image", "images") : "Terminé";
    } else if (job.total) {
      els.jobCount.textContent = `${Number(job.done || 0)} / ${Number(job.total)}`;
    } else {
      els.jobCount.textContent = running ? `${Math.round(progress)} %` : "";
    }
    els.jobElapsed.textContent = job.elapsed ? formatElapsed(job.elapsed) : "";


    if (els.jobResume) {
      const showResume =
        job.status === "cancelled" || job.status === "error" || job.status === "interrupted";
      els.jobResume.hidden = !showResume;
      if (showResume) {
        els.jobResume.title = `Reprendre (${job.downloaded_urls?.length || 0} image(s) deja telechargee(s))`;
      }
    }
    const lines = Array.isArray(job.log) ? job.log.slice(-12) : [];
    els.jobLog.textContent = lines.join("\n");
    els.jobLog.scrollTop = els.jobLog.scrollHeight;
  }

  function renderPreview(previews) {
    if (!els.jobPreviewPanel) return;
    if (!state.previewEnabled) {
      state.previewSignature = "";
      els.jobPreviewPanel.hidden = true;
      return;
    }
    if (!previews || !previews.length) {
      state.previewSignature = "";
      els.jobPreviewPanel.hidden = true;
      return;
    }
    const limited = previews.slice(0, 20);
    // Le panneau est rafraichi a chaque sondage du job : ne reconstruire le DOM
    // (et ne relancer les requetes de vignettes) que si la liste a change.
    const signature = limited.map((item) => item.thumb_url || item.image_url).join("|");
    if (signature === state.previewSignature) return;
    state.previewSignature = signature;

    els.jobPreviewPanel.hidden = false;
    els.jobPreviewCount.textContent = `${limited.length} image(s) trouvée(s)`;
    els.jobPreviewGrid.innerHTML = limited
      .map(
        (item, index) => {
          // thumb_url = miniature fournie par la source : beaucoup plus legere
          // que l'image complete, donc l'apercu n'entre pas en concurrence avec
          // les telechargements.
          const source = item.thumb_url || item.image_url;
          const thumbSrc = source
            ? `/api/thumb?path=${encodeURIComponent(source)}&w=200`
            : "";
          return `
        <div class="preview-card" data-index="${index}">
          <img class="preview-img" data-src="${escapeHtml(thumbSrc)}" alt="${escapeHtml(item.title || "")}" decoding="async" loading="lazy" onerror="this.style.display='none';">
          <div class="preview-info">
            <div class="preview-title" title="${escapeHtml(item.title || "")}">${escapeHtml(item.title || "Sans titre")}</div>
            <div class="preview-meta">${escapeHtml(item.provider || "")} ${item.width && item.height ? "· " + item.width + "×" + item.height : ""}</div>
          </div>
        </div>`;
        }
      )
      .join("");
    observePreviewImages();
  }

  function observePreviewImages() {
    if (!window.IntersectionObserver) {
      $$(".preview-img[data-src]").forEach((img) => {
        img.src = img.dataset.src;
        delete img.dataset.src;
      });
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            const img = entry.target;
            if (img.dataset.src) {
              img.src = img.dataset.src;
              delete img.dataset.src;
            }
            observer.unobserve(img);
          }
        }
      },
      { rootMargin: "300px", threshold: 0 }
    );
    $$(".preview-img[data-src]").forEach((img) => observer.observe(img));
  }

  async function finishJob(job) {
    state.jobStatus = "done";
    state.jobId = null;
    window.clearTimeout(state.pollTimer);
    renderJob(job);
    setSearchBusy(false);
    if (els.jobPreviewPanel) els.jobPreviewPanel.hidden = true;
    notifyDone(job);

    const target = job.result?.folder || job.folder || "";
    const count = Number(job.result?.count || 0);
    showToast(
      count
        ? `${plural(count, "image téléchargée", "images téléchargées")} dans « ${target} ».`
        : "Recherche terminée.",
      "success",
      6000
    );

    try {
      const data = await api("/api/state");
      if (target) state.currentFolder = target;
      state.filter = "";
      if (els.imageFilter) els.imageFilter.value = "";
      applyState(data);
      await loadImages();
      $(".gallery-section")?.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (error) {
      showToast(error.message, "error");
    }

    state.jobAutoHide = window.setTimeout(() => {
      els.jobPanel.hidden = true;
    }, 9000);
  }

  function failJob(job) {
    state.jobStatus = "error";
    state.jobId = null;
    window.clearTimeout(state.pollTimer);
    if (els.jobPreviewPanel) els.jobPreviewPanel.hidden = true;
    if (job.status === "error") {
      renderJob(job);
    } else {
      renderJob({
        status: "error",
        message: job.message,
        error: job.message,
        progress: 100,
        log: [],
      });
    }
    setSearchBusy(false);
    showToast(job.message || "La recherche a échoué.", "error", 7000);
  }

  /* ------------------------------------------------------------
     Dossiers : création / suppression
     ------------------------------------------------------------ */

  function openFolderDialog(intent = "navigate") {
    state.folderIntent = intent;
    state.renamingFolder = "";
    els.folderError.hidden = true;
    els.folderName.value = "";
    if (els.folderDialogTitle) els.folderDialogTitle.textContent = "Nouveau dossier";
    if (els.folderDialogHint) {
      els.folderDialogHint.textContent = "Il sera créé dans votre répertoire de bibliothèque.";
    }
    els.folderSubmit.textContent = "Créer le dossier";
    els.folderDialog.showModal();
    window.setTimeout(() => els.folderName.focus(), 60);
  }

  function openRenameDialog(name) {
    state.folderIntent = "rename";
    state.renamingFolder = name;
    els.folderError.hidden = true;
    els.folderName.value = name;
    if (els.folderDialogTitle) els.folderDialogTitle.textContent = "Renommer le dossier";
    if (els.folderDialogHint) {
      els.folderDialogHint.textContent = `« ${name} » sera renommé dans votre bibliothèque.`;
    }
    els.folderSubmit.textContent = "Renommer";
    els.folderDialog.showModal();
    window.setTimeout(() => {
      els.folderName.focus();
      els.folderName.select();
    }, 60);
  }

  async function submitFolder(event) {
    event.preventDefault();
    const name = els.folderName.value.trim();
    if (!name) {
      els.folderError.textContent = "Indiquez un nom de dossier.";
      els.folderError.hidden = false;
      return;
    }
    els.folderError.hidden = true;
    els.folderSubmit.disabled = true;
    els.folderSubmit.textContent = "Création…";
    const renaming = state.renamingFolder;
    try {
      if (renaming) {
        const data = await api("/api/folders/rename", {
          method: "POST",
          body: { old_name: renaming, new_name: name },
        });
        els.folderDialog.close();
        showToast(`« ${renaming} » renommé en « ${data.name} ».`);
        if (state.currentFolder === renaming) state.currentFolder = data.name;
        await loadState();
        await loadImages();
        return;
      }
      const data = await api("/api/folders", { method: "POST", body: { name } });
      els.folderDialog.close();
      showToast(`Le dossier « ${data.folder} » est prêt.`);
      await loadState();
      if (state.folderIntent === "search") {
        els.searchFolder.value = data.folder;
        els.searchInput.focus();
      } else {
        await selectFolder(data.folder, { scroll: true });
      }
    } catch (error) {
      els.folderError.textContent = error.message;
      els.folderError.hidden = false;
    } finally {
      els.folderSubmit.disabled = false;
      els.folderSubmit.textContent = state.renamingFolder ? "Renommer" : "Créer le dossier";
    }
  }

  async function deleteFolder(name) {
    const folder = state.folders.find((item) => item.name === name);
    const count = Number(folder?.count || 0);
    const detail = count
      ? `Le dossier « ${name} » et ses ${plural(count, "image", "images")} seront définitivement supprimés.`
      : `Le dossier « ${name} » sera définitivement supprimé.`;
    const confirmed = await confirmAction({
      title: "Supprimer ce dossier ?",
      message: detail,
      confirmLabel: "Supprimer le dossier",
    });
    if (!confirmed) return;

    try {
      const data = await api("/api/folders", {
        method: "DELETE",
        body: { path: name, confirm: true },
      });
      showToast(`Dossier « ${name} » mis à la corbeille.`, "success", 7000, {
        label: "Annuler",
        onClick: () => restoreTrashEntries([data.trash_id]),
      });
      if (state.currentFolder === name) state.currentFolder = "";
      closeLightbox();
      await refreshData();
    } catch (error) {
      showToast(error.message, "error", 6000);
    }
  }

  /* ------------------------------------------------------------
     Suppression d'image
     ------------------------------------------------------------ */

  function findImage(path) {
    return state.images.find((item) => item.path === path) || null;
  }

  async function deleteImage(path) {
    const image = findImage(path);
    const label = image ? image.title || image.name : path;
    const confirmed = await confirmAction({
      title: "Supprimer cette image ?",
      message: `« ${label} » sera définitivement supprimée de votre bibliothèque.`,
      confirmLabel: "Supprimer l'image",
    });
    if (!confirmed) return;

    try {
      const data = await api("/api/images", {
        method: "DELETE",
        body: { path, confirm: true },
      });
      closeLightbox();
      const trashId = data.trash_id;
      showToast(`Image mise à la corbeille (${formatBytes(data.freed)}).`, "success", 7000, {
        label: "Annuler",
        onClick: () => restoreTrashEntries([trashId]),
      });
      await refreshData();
    } catch (error) {
      showToast(error.message, "error", 6000);
    }
  }

  function confirmAction({ title, message, confirmLabel = "Supprimer" }) {
    els.confirmTitle.textContent = title;
    els.confirmMessage.textContent = message;
    els.confirmOk.textContent = confirmLabel;
    els.confirmCancel.focus();
    return new Promise((resolve) => {
      const dialog = els.confirmDialog;
      const onClose = () => {
        dialog.removeEventListener("close", onClose);
        resolve(dialog.returnValue === "confirm");
      };
      dialog.addEventListener("close", onClose);
      dialog.showModal();
    });
  }

  /* ------------------------------------------------------------
     Lightbox
     ------------------------------------------------------------ */

  function openLightbox(path) {
    const index = state.rendered.findIndex((item) => item.path === path);
    if (index < 0) return;
    state.lightboxIndex = index;
    state.lastFocused = document.activeElement;
    els.lightbox.hidden = false;
    document.body.classList.add("lightbox-open");
    renderLightbox();
    els.lightboxClose.focus();
  }

  function renderLightbox() {
    const item = state.rendered[state.lightboxIndex];
    if (!item) {
      closeLightbox();
      return;
    }
    const title = item.title && item.title !== "Sans titre" ? item.title : item.name;
    els.lightboxImage.src = thumbUrl(item.path, 1600, item.mtime);
    els.lightboxImage.alt = title;
    els.lightboxTitle.textContent = title;
    const dimensions = item.width && item.height ? `${item.width} × ${item.height}` : "dimensions inconnues";
    const meta = [
      dimensions,
      formatBytes(item.size),
      item.provider,
      formatDate(item.mtime),
    ].filter(Boolean);
    els.lightboxMeta.textContent = meta.join(" · ");
    els.lightboxPath.textContent = item.path;
    if (els.lightboxTitleInput) {
      els.lightboxTitleInput.value = item.title && item.title !== "Sans titre" ? item.title : "";
      els.lightboxTitleInput.placeholder = item.name;
    }
    if (item.source_url) {
      els.lightboxSource.href = item.source_url;
      els.lightboxSource.hidden = false;
    } else {
      els.lightboxSource.hidden = true;
      els.lightboxSource.href = "#";
    }
    els.lightboxDownload.href = downloadUrl(item.path);
    els.lightboxDownload.setAttribute("download", item.name);
    els.lightboxDelete.dataset.path = item.path;
    els.lightboxPrev.disabled = state.rendered.length <= 1;
    els.lightboxNext.disabled = state.rendered.length <= 1;
  }

  function stepLightbox(direction) {
    if (!state.rendered.length) return;
    const length = state.rendered.length;
    state.lightboxIndex = (state.lightboxIndex + direction + length) % length;
    renderLightbox();
  }

  function closeLightbox() {
    if (els.lightbox.hidden) return;
    els.lightbox.hidden = true;
    document.body.classList.remove("lightbox-open");
    els.lightboxImage.removeAttribute("src");
    state.lightboxIndex = -1;
    if (state.lastFocused && typeof state.lastFocused.focus === "function") {
      state.lastFocused.focus();
    }
  }

  async function browseFolder() {
    if (!window.showDirectoryPicker) {
      showToast(
        "Le sélecteur de dossier natif n'est pas supporté par ce navigateur. Copiez-collez le chemin manuellement.",
        "info",
        6000
      );
      els.rootPathInput.focus();
      return;
    }
    try {
      const handle = await window.showDirectoryPicker();
      // `handle.path` n'existe plus dans les navigateurs actuels : on affiche
      // le nom du dossier et on laisse l'utilisateur compléter le chemin.
      const path = handle.path;
      if (typeof path === "string" && path) {
        els.rootPathInput.value = path;
      } else {
        showToast(
          `Dossier « ${handle.name} » sélectionné. Le navigateur ne transmet pas le chemin complet : complétez-le (ex. D:\\images\\${handle.name}).`,
          "info",
          8000
        );
        if (!els.rootPathInput.value) els.rootPathInput.value = handle.name;
      }
      els.rootError.hidden = true;
      els.rootPathInput.focus();
    } catch (error) {
      if (error.name !== "AbortError") {
        showToast("Impossible d'ouvrir le sélecteur de dossier.", "error", 5000);
      }
    }
  }

  /* ------------------------------------------------------------
     Changement de racine
     ------------------------------------------------------------ */

  function openRootDialog() {
    els.rootError.hidden = true;
    els.rootPathInput.value = state.root;
    els.rootDialog.showModal();
    window.setTimeout(() => {
      els.rootPathInput.focus();
      els.rootPathInput.select();
    }, 60);
  }

  async function submitRoot(event) {
    event.preventDefault();
    const path = els.rootPathInput.value.trim();
    if (!path) {
      els.rootError.textContent = "Indiquez un chemin.";
      els.rootError.hidden = false;
      return;
    }
    els.rootError.hidden = true;
    els.rootSubmit.disabled = true;
    els.rootSubmit.textContent = "Application…";
    try {
      const data = await api("/api/root", { method: "POST", body: { path } });
      els.rootDialog.close();
      state.currentFolder = "";
      state.filter = "";
      if (els.imageFilter) els.imageFilter.value = "";
      applyState(data);
      els.searchFolder.value = "";
      await loadImages();
      setSidebar(false);
      showToast("Répertoire de la bibliothèque mis à jour.");
    } catch (error) {
      els.rootError.textContent = error.message;
      els.rootError.hidden = false;
    } finally {
      els.rootSubmit.disabled = false;
      els.rootSubmit.textContent = "Appliquer";
    }
  }

  /* ------------------------------------------------------------
     Événements
     ------------------------------------------------------------ */

  async function saveApiKey(provider, key) {
    try {
      const data = await api("/api/config/api-key", {
        method: "POST",
        body: { provider, key },
      });
      state.apiKeys[provider] = Boolean(data.configured);
      if (provider === "unsplash") state.unsplashKeyConfigured = state.apiKeys.unsplash;
      return data;
    } catch (error) {
      showToast(error.message, "error", 6000);
      return null;
    }
  }

  function updateSourceUI() {
    if (!els.sourceCheckboxes || !els.sourceBadge) return;
    const all = state.selectedSources.includes("all");
    const individual = state.selectedSources.filter((source) => source !== "all");

    els.sourceCheckboxes.forEach((cb) => {
      if (cb.value === "all") cb.checked = all;
      else cb.checked = individual.includes(cb.value);
    });

    const total = els.sourceCheckboxes.filter((cb) => cb.value !== "all").length;
    els.sourceBadge.textContent = all ? String(total) : String(individual.length);
    els.sourceTriggerText.textContent = all
      ? "Toutes"
      : individual.join(", ") || "Aucune";
  }

  /* ------------------------------------------------------------
     Historique des recherches / notifications / vue
     ------------------------------------------------------------ */

  const HISTORY_KEY = "imagefinder-history";
  const VIEW_KEY = "imagefinder-view";
  const HISTORY_MAX = 12;

  function loadHistory() {
    try {
      const raw = localStorage.getItem(HISTORY_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      state.history = Array.isArray(parsed) ? parsed.slice(0, HISTORY_MAX) : [];
    } catch {
      state.history = [];
    }
  }

  function rememberSearch(query, folder) {
    const text = String(query || "").trim();
    if (!text) return;
    state.history = [
      { query: text, folder: folder || "", at: Date.now() },
      ...state.history.filter((item) => item.query !== text),
    ].slice(0, HISTORY_MAX);
    try {
      localStorage.setItem(HISTORY_KEY, JSON.stringify(state.history));
    } catch {
      /* stockage indisponible */
    }
    renderHistory();
  }

  function renderHistory() {
    if (!els.historyItems || !els.historyBar) return;
    if (!state.history.length) {
      els.historyBar.hidden = true;
      return;
    }
    els.historyBar.hidden = false;
    els.historyItems.innerHTML = state.history
      .map(
        (item, index) =>
          `<button class="history-chip" type="button" data-index="${index}" title="${escapeHtml(item.query)}">${escapeHtml(item.query)}</button>`
      )
      .join("");
  }

  function applyView(view) {
    state.view = view === "list" ? "list" : "grid";
    if (els.gallery) els.gallery.classList.toggle("is-list", state.view === "list");
    if (els.galleryLoading) els.galleryLoading.classList.toggle("is-list", state.view === "list");
    els.viewGridBtn?.classList.toggle("is-active", state.view === "grid");
    els.viewListBtn?.classList.toggle("is-active", state.view === "list");
    try {
      localStorage.setItem(VIEW_KEY, state.view);
    } catch {
      /* stockage indisponible */
    }
  }

  function notifyDone(job) {
    const count = Number(job.result?.count || 0);
    const label = count
      ? plural(count, "image téléchargée", "images téléchargées")
      : "Recherche terminée";
    document.title = `✓ ${label} — Image Finder`;
    window.setTimeout(() => {
      document.title = state.currentFolder
        ? `${state.currentFolder} — Image Finder`
        : "Image Finder — bibliothèque visuelle";
    }, 10000);
    try {
      if ("Notification" in window && window.Notification.permission === "granted") {
        new window.Notification("Image Finder", { body: label, tag: "image-finder" });
      }
    } catch {
      /* notifications indisponibles */
    }
  }

  function askNotificationPermission() {
    try {
      if ("Notification" in window && window.Notification.permission === "default") {
        window.Notification.requestPermission();
      }
    } catch {
      /* ignore */
    }
  }

  /* ------------------------------------------------------------
     Corbeille
     ------------------------------------------------------------ */

  async function openTrash() {
    els.trashList.innerHTML = '<div class="duplicates-empty">Chargement…</div>';
    els.trashHint.textContent = "";
    els.trashDialog.showModal();
    try {
      const data = await api("/api/trash");
      state.trashIds = (data.items || []).map((item) => item.id);
      if (!data.items || !data.items.length) {
        els.trashList.innerHTML = '<div class="duplicates-empty">La corbeille est vide.</div>';
      } else {
        els.trashList.innerHTML = data.items
          .map((item) => {
            const when = formatDate(Math.round(Number(item.deleted_at) || 0));
            const preview =
              item.kind === "image"
                ? `<img src="/api/trash/thumb?id=${encodeURIComponent(item.id)}" alt="" loading="lazy">`
                : `<span class="folder-icon">${icon("folder")}</span>`;
            return `<div class="trash-item" data-id="${escapeHtml(item.id)}">
              ${preview}
              <div class="meta">
                <strong>${escapeHtml(item.name)}</strong>
                ${escapeHtml(item.origin || "")} · ${formatBytes(item.size)} · ${when}
              </div>
              <button class="btn btn-small" type="button" data-restore="${escapeHtml(item.id)}">Restaurer</button>
            </div>`;
          })
          .join("");
      }
      els.trashHint.textContent = data.count
        ? `${plural(data.count, "élément", "éléments")} · ${formatBytes(data.bytes)}`
        : "Rien à restaurer.";
      els.trashEmpty.disabled = !data.count;
    } catch (error) {
      els.trashList.innerHTML = `<div class="duplicates-empty">${escapeHtml(error.message)}</div>`;
    }
  }

  async function restoreTrashEntries(ids) {
    try {
      const data = await api("/api/trash/restore", { method: "POST", body: { ids } });
      const restored = (data.restored || []).length;
      showToast(`${plural(restored, "élément restauré", "éléments restaurés")}.`);
      await refreshData();
      if (els.trashDialog.open) await openTrash();
    } catch (error) {
      showToast(error.message, "error", 6000);
    }
  }

  async function emptyTrash() {
    const confirmed = await confirmAction({
      title: "Vider la corbeille ?",
      message: "Les éléments de la corbeille seront supprimés définitivement.",
      confirmLabel: "Vider définitivement",
    });
    if (!confirmed) return;
    try {
      const data = await api("/api/trash/empty", { method: "POST" });
      showToast(`Corbeille vidée (${formatBytes(data.freed)} libérés).`);
      await refreshData();
      await openTrash();
    } catch (error) {
      showToast(error.message, "error", 6000);
    }
  }

  /* ------------------------------------------------------------
     Doublons visuels
     ------------------------------------------------------------ */

  async function openDuplicates() {
    els.duplicatesList.innerHTML = "";
    els.duplicatesHint.textContent = "Analyse de la bibliothèque…";
    els.duplicatesTrash.hidden = true;
    els.duplicatesDialog.showModal();
    try {
      const data = await api("/api/duplicates");
      state.duplicateGroups = data.groups || [];
      if (!state.duplicateGroups.length) {
        els.duplicatesHint.textContent = "Aucun doublon détecté.";
        els.duplicatesList.innerHTML =
          '<div class="duplicates-empty">Toutes les images sont différentes.</div>';
        return;
      }
      els.duplicatesHint.textContent = `${plural(data.groups_count, "groupe", "groupes")} · ${plural(
        data.duplicates,
        "doublon",
        "doublons"
      )} · ${formatBytes(data.wasted_bytes)} récupérables`;
      els.duplicatesList.innerHTML = state.duplicateGroups
        .map(
          (group, index) => `<div class="duplicate-group" data-group="${index}">
            <div class="thumbs">
              ${group
                .slice(0, 6)
                .map(
                  (item, position) =>
                    `<img src="${thumbUrl(item.path, 120, item.mtime)}" alt="" loading="lazy" title="${escapeHtml(
                      item.name
                    )}${position === 0 ? " (gardée)" : " (doublon)"}">`
                )
                .join("")}
            </div>
            <div class="meta">
              <strong>${escapeHtml(group[0].name)}</strong>
              ${plural(group.length, "image identique", "images identiques")} · la plus grande est gardée
            </div>
          </div>`
        )
        .join("");
      els.duplicatesTrash.hidden = false;
    } catch (error) {
      els.duplicatesHint.textContent = error.message;
      els.duplicatesList.innerHTML = "";
    }
  }

  async function trashDuplicates() {
    const extra = [];
    for (const group of state.duplicateGroups) {
      for (const item of group.slice(1)) extra.push(item.path);
    }
    if (!extra.length) return;
    const confirmed = await confirmAction({
      title: "Mettre les doublons à la corbeille ?",
      message: `${plural(extra.length, "doublon", "doublons")} seront déplacés vers la corbeille (récupérables).`,
      confirmLabel: "Mettre à la corbeille",
    });
    if (!confirmed) return;
    try {
      const data = await api("/api/delete-selection", {
        method: "POST",
        body: { paths: extra },
      });
      showToast(`${plural(data.deleted, "doublon", "doublons")} à la corbeille.`);
      els.duplicatesDialog.close();
      await refreshData();
    } catch (error) {
      showToast(error.message, "error", 6000);
    }
  }

  /* ------------------------------------------------------------
     Renommage de la selection
     ------------------------------------------------------------ */

  function openRenameSelection() {
    if (!state.selection.paths.size) return;
    els.renameError.hidden = true;
    const first = Array.from(state.selection.paths)[0] || "";
    const folderOfSelection = first.includes("/") ? first.split("/")[0] : "";
    els.renameBase.value = state.currentFolder || folderOfSelection || state.filter || "images";
    els.renameDialog.showModal();
    window.setTimeout(() => {
      els.renameBase.focus();
      els.renameBase.select();
    }, 60);
  }

  async function submitRenameSelection(event) {
    event.preventDefault();
    const base = els.renameBase.value.trim();
    if (!base) {
      els.renameError.textContent = "Indiquez un nom de base.";
      els.renameError.hidden = false;
      return;
    }
    const paths = Array.from(state.selection.paths);
    if (!paths.length) return;
    els.renameSubmit.disabled = true;
    try {
      const data = await api("/api/rename-selection", {
        method: "POST",
        body: { paths, base },
      });
      els.renameDialog.close();
      state.selection.paths.clear();
      updateSelectionBar();
      showToast(`${plural(data.renamed, "fichier renommé", "fichiers renommés")}.`);
      await refreshData();
    } catch (error) {
      els.renameError.textContent = error.message;
      els.renameError.hidden = false;
    } finally {
      els.renameSubmit.disabled = false;
    }
  }

  /* ------------------------------------------------------------
     Titre + avis (lightbox)
     ------------------------------------------------------------ */

  async function saveTitle() {
    const item = state.rendered[state.lightboxIndex];
    if (!item || !els.lightboxTitleInput) return;
    const title = els.lightboxTitleInput.value.trim();
    if (!title || title === item.title) return;
    try {
      await api("/api/images", { method: "PATCH", body: { path: item.path, title } });
      item.title = title;
      els.lightboxTitle.textContent = title;
      showToast("Titre enregistré.");
    } catch (error) {
      showToast(error.message, "error", 6000);
    }
  }

  async function sendFeedback(verdict) {
    const item = state.rendered[state.lightboxIndex];
    if (!item) return;
    const provider = item.provider || "";
    if (!provider) {
      showToast("Aucune source associée à cette image.", "info", 3500);
      return;
    }
    try {
      const data = await api("/api/feedback", {
        method: "POST",
        body: { provider, verdict },
      });
      showToast(`Merci ! ${provider} : poids ${Number(data.weights[provider]).toFixed(2)}`, "success", 3200);
    } catch (error) {
      showToast(error.message, "error", 6000);
    }
  }

  /* ------------------------------------------------------------
     Rangement de l'inbox
     ------------------------------------------------------------ */

  async function tidyInbox() {
    try {
      const plan = await api("/api/inbox/plan");
      if (!plan.files) {
        showToast("Rien à ranger : aucune image posée à plat dans inbox/.", "info", 4000);
        return;
      }
      const detail = Object.entries(plan.groups)
        .map(([subject, names]) => `• ${subject} : ${names.length} image(s)`)
        .join("\n");
      const confirmed = await confirmAction({
        title: "Ranger l'inbox ?",
        message: `${plan.files} image(s) seront déplacées dans ${Object.keys(plan.groups).length} sous-dossier(s) :\n${detail}`,
        confirmLabel: "Ranger",
      });
      if (!confirmed) return;
      const result = await api("/api/inbox/tidy", { method: "POST" });
      showToast(`${plural(result.moved, "image rangée", "images rangées")}.`);
      await refreshData();
    } catch (error) {
      showToast(error.message, "error", 6000);
    }
  }

  function bindEvents() {
    els.searchForm.addEventListener("submit", (event) => {
      event.preventDefault();
      startSearch();
    });

    $$(".chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        els.searchInput.value = chip.dataset.query || chip.textContent.trim();
        els.searchInput.focus();
        startSearch();
      });
    });

    els.newFolderBtn.addEventListener("click", () => openFolderDialog("navigate"));
    els.newFolderInline.addEventListener("click", () => openFolderDialog("search"));
    els.folderForm.addEventListener("submit", submitFolder);
    els.folderDialog.addEventListener("close", () => {
      els.folderError.hidden = true;
      state.renamingFolder = "";
    });

    els.folderList.addEventListener("click", (event) => {
      const zipButton = event.target.closest(".folder-zip");
      if (zipButton) {
        event.stopPropagation();
        const folder = zipButton.dataset.folder || "";
        if (state.job && state.job.status === "running") {
          showToast(
            "Attendez la fin de la recherche avant de telecharger le dossier.",
            "info"
          );
          return;
        }
        window.location.href = `/api/folder/zip?folder=${encodeURIComponent(folder)}`;
        return;
      }
      const renameButton = event.target.closest(".folder-rename");
      if (renameButton) {
        event.stopPropagation();
        openRenameDialog(renameButton.dataset.folder);
        return;
      }
      const deleteButton = event.target.closest(".folder-delete");
      if (deleteButton) {
        event.stopPropagation();
        deleteFolder(deleteButton.dataset.folder);
        return;
      }
      const item = event.target.closest(".folder-item");
      if (item) selectFolder(item.dataset.folder, { scroll: true });
    });

    els.folderList.addEventListener("dblclick", (event) => {
      const item = event.target.closest(".folder-item");
      if (!item || event.target.closest("button")) return;
      event.preventDefault();
      openRenameDialog(item.dataset.folder);
    });

    els.folderList.addEventListener("keydown", (event) => {
      const item = event.target.closest(".folder-item");
      if (!item) return;
      if (event.key === "F2") {
        event.preventDefault();
        openRenameDialog(item.dataset.folder);
        return;
      }
      if (event.key !== "Enter" && event.key !== " ") return;
      if (event.target.closest("button")) return;
      event.preventDefault();
      selectFolder(item.dataset.folder, { scroll: true });
    });

    els.navAll.addEventListener("click", () =>
      selectFolder("", { scroll: true })
    );

    // Historique des recherches
    els.historyItems?.addEventListener("click", (event) => {
      const chip = event.target.closest(".history-chip");
      if (!chip) return;
      const entry = state.history[Number(chip.dataset.index)];
      if (!entry) return;
      els.searchInput.value = entry.query;
      if (entry.folder && state.folders.some((folder) => folder.name === entry.folder)) {
        els.searchFolder.value = entry.folder;
      }
      els.searchInput.focus();
      startSearch();
    });
    els.historyClear?.addEventListener("click", () => {
      state.history = [];
      try {
        localStorage.removeItem(HISTORY_KEY);
      } catch {
        /* stockage indisponible */
      }
      renderHistory();
    });

    // Vue grille / liste
    els.viewGridBtn?.addEventListener("click", () => applyView("grid"));
    els.viewListBtn?.addEventListener("click", () => applyView("list"));

    // Relancer la recherche du dossier courant
    els.reloadSearchBtn?.addEventListener("click", reloadFolderSearch);

    // Corbeille
    els.trashBtn?.addEventListener("click", openTrash);
    els.trashEmpty?.addEventListener("click", emptyTrash);
    els.trashList?.addEventListener("click", (event) => {
      const button = event.target.closest("[data-restore]");
      if (button) restoreTrashEntries([button.dataset.restore]);
    });

    // Doublons
    els.duplicatesBtn?.addEventListener("click", openDuplicates);
    els.duplicatesTrash?.addEventListener("click", trashDuplicates);

    // Renommage de la selection
    els.selectionRename?.addEventListener("click", openRenameSelection);
    els.renameForm?.addEventListener("submit", submitRenameSelection);
    els.renameDialog?.addEventListener("close", () => {
      els.renameError.hidden = true;
    });

    // Titre + avis dans la lightbox
    els.lightboxTitleSave?.addEventListener("click", saveTitle);
    els.lightboxTitleInput?.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        saveTitle();
      }
    });
    els.feedbackUp?.addEventListener("click", () => sendFeedback("up"));
    els.feedbackDown?.addEventListener("click", () => sendFeedback("down"));

    // Ranger l'inbox
    els.tidyInboxBtn?.addEventListener("click", tidyInbox);

    els.themeBtn.addEventListener("click", toggleTheme);
    els.menuBtn.addEventListener("click", () => setSidebar(true));
    els.sidebarClose.addEventListener("click", () => setSidebar(false));
    els.sidebarScrim.addEventListener("click", () => setSidebar(false));

    els.changeRootBtn.addEventListener("click", openRootDialog);
    els.rootBrowseBtn.addEventListener("click", browseFolder);
    els.rootForm.addEventListener("submit", submitRoot);
    els.rootDialog.addEventListener("close", () => {
      els.rootError.hidden = true;
    });

    els.imageFilter.addEventListener("input", () => {
      state.filter = els.imageFilter.value;
      window.clearTimeout(state.filterDebounce);
      state.filterDebounce = window.setTimeout(() => {
        state.pagination.page = 1;
        loadImages();
      }, 250);
    });

    els.sortSelect.addEventListener("change", () => {
      state.sort = els.sortSelect.value;
      state.pagination.page = 1;
      loadImages();
    });

    els.refreshBtn.addEventListener("click", async () => {
      els.refreshBtn.classList.add("spinning");
      try {
        await refreshData();
        showToast("Galerie actualisée.", "info", 2200);
      } finally {
        els.refreshBtn.classList.remove("spinning");
      }
    });

    els.pageSizeSelect.addEventListener("change", () => {
      state.pagination.pageSize = Number(els.pageSizeSelect.value) || 50;
      state.pagination.page = 1;
      loadImages();
    });

    els.paginationPrev.addEventListener("click", () => {
      if (state.pagination.page > 1) {
        state.pagination.page -= 1;
        loadImages();
      }
    });

    els.paginationNext.addEventListener("click", () => {
      if (state.pagination.page < state.pagination.totalPages) {
        state.pagination.page += 1;
        loadImages();
      }
    });

    els.clearCacheBtn.addEventListener("click", async () => {
      try {
        const data = await api("/api/cache/clear", { method: "POST" });
        showToast(`Cache vidé : ${formatBytes(data.freed)} libérés (${data.count} fichiers).`);
        await loadState();
      } catch (error) {
        showToast(error.message, "error", 6000);
      }
    });

    els.inboxToggle.addEventListener("change", async () => {
      state.inboxMode = els.inboxToggle.checked;
      try {
        const data = await api("/api/config/inbox", {
          method: "POST",
          body: { inbox_mode: state.inboxMode },
        });
        state.inboxMode = Boolean(data.inbox_mode);
        els.inboxToggle.checked = state.inboxMode;
        showToast(
          state.inboxMode
            ? "Mode Inbox active : les recherches iront dans le dossier inbox/"
            : "Mode Inbox desactive : les recherches iront directement dans les dossiers",
          "info",
          4000
        );
      } catch (error) {
        showToast(error.message, "error", 6000);
        els.inboxToggle.checked = !state.inboxMode;
        state.inboxMode = els.inboxToggle.checked;
      }
    });

    if (els.localPasswordToggle) {
      els.localPasswordToggle.addEventListener("change", async () => {
        const voulu = els.localPasswordToggle.checked;
        try {
          const data = await api("/api/config/local-auth", {
            method: "POST",
            body: { enabled: voulu },
          });
          state.localPassword = Boolean(data.local_password);
          els.localPasswordToggle.checked = state.localPassword;
          showToast(
            state.localPassword
              ? "Mot de passe demandé aussi sur ce PC"
              : "Ce PC entre sans mot de passe (Internet reste protégé)",
            "info",
            5000
          );
        } catch (error) {
          els.localPasswordToggle.checked = !voulu;
          showToast(error.message, "error", 6000);
        }
      });
    }

    if (els.sessionSelect) {
      els.sessionSelect.addEventListener("change", async () => {
        const voulu = Number(els.sessionSelect.value);
        const avant = state.sessionMinutes;
        try {
          const data = await api("/api/config/session", {
            method: "POST",
            body: { minutes: voulu },
          });
          state.sessionMinutes = Number(data.session_minutes);
          els.sessionSelect.value = String(state.sessionMinutes);
          showToast(
            `Session valable ${formaterDuree(state.sessionMinutes)} sans activité`,
            "info",
            5000
          );
        } catch (error) {
          state.sessionMinutes = avant;
          if (avant) els.sessionSelect.value = String(avant);
          showToast(error.message, "error", 6000);
        }
      });
    }

    els.previewToggle.addEventListener("change", async () => {
      state.previewEnabled = els.previewToggle.checked;
      try {
        const data = await api("/api/config/preview", {
          method: "POST",
          body: { preview_enabled: state.previewEnabled },
        });
        state.previewEnabled = Boolean(data.preview_enabled);
        els.previewToggle.checked = state.previewEnabled;
        showToast(
          state.previewEnabled
            ? "Aperçu des résultats activé"
            : "Aperçu des résultats désactivé",
          "info",
          4000
        );
      } catch (error) {
        showToast(error.message, "error", 6000);
        els.previewToggle.checked = !state.previewEnabled;
        state.previewEnabled = els.previewToggle.checked;
      }
    });

    els.unsplashKeyToggle.addEventListener("click", () => {
      const expanded = els.unsplashKeyToggle.getAttribute("aria-expanded") === "true";
      const body = els.unsplashKeyField.querySelector(".field-body");
      els.unsplashKeyToggle.setAttribute("aria-expanded", String(!expanded));
      body.hidden = expanded;
    });

    els.unsplashKeySave.addEventListener("click", async () => {
      const key = (els.unsplashKey.value || "").trim();
      const data = await saveApiKey("unsplash", key);
      if (!data) return;
      const body = els.unsplashKeyField.querySelector(".field-body");
      if (body) body.hidden = true;
      els.unsplashKeyToggle.setAttribute("aria-expanded", "false");
      if (els.unsplashKeyStatus) {
        els.unsplashKeyStatus.textContent = state.apiKeys.unsplash
          ? "Cle Unsplash enregistree"
          : "Cle Unsplash supprimee";
      }
      showToast(
        data.configured
          ? "Cle Unsplash enregistree (source Unsplash disponible)"
          : "Cle Unsplash supprimee",
        "info",
        4000
      );
    });

    els.searchSource.addEventListener("click", () => {
      const expanded = els.searchSource.getAttribute("aria-expanded") === "true";
      els.searchSource.setAttribute("aria-expanded", String(!expanded));
      els.sourceList.hidden = expanded;
    });

    document.addEventListener("click", (event) => {
      if (!els.sourceMulti.contains(event.target)) {
        els.searchSource.setAttribute("aria-expanded", "false");
        els.sourceList.hidden = true;
      }
    });

    const allSourceValues = els.sourceCheckboxes
      .map((cb) => cb.value)
      .filter((value) => value !== "all");
    const defaultSourceValues = ["yandex", "commons", "ddg", "openverse", "unsplash"];

    els.sourceCheckboxes.forEach((cb) => {
      cb.addEventListener("change", () => {
        if (cb.value === "all") {
          state.selectedSources = cb.checked
            ? ["all", ...allSourceValues]
            : defaultSourceValues.filter((value) => allSourceValues.includes(value));
          updateSourceUI();
          return;
        }

        const individual = state.selectedSources.filter((source) => source !== "all");
        if (cb.checked) {
          if (!individual.includes(cb.value)) individual.push(cb.value);
        } else {
          const position = individual.indexOf(cb.value);
          if (position >= 0) individual.splice(position, 1);
        }

        if (!individual.length) {
          // Eviter une selection vide : on revient a "toutes les sources".
          state.selectedSources = ["all", ...allSourceValues];
          showToast("Au moins une source doit rester active.", "info", 3000);
          updateSourceUI();
          return;
        }

        const complete =
          individual.length === allSourceValues.length &&
          allSourceValues.every((value) => individual.includes(value));
        state.selectedSources = complete ? ["all", ...allSourceValues] : individual;
        updateSourceUI();
      });
    });

    els.selectionSelectAll.addEventListener("click", toggleSelectAll);

    els.selectionDownload.addEventListener("click", downloadSelection);

    els.selectionDelete.addEventListener("click", deleteSelection);

    els.selectionDestination.addEventListener("change", () => {
      state.selection.mode = els.selectionDestination.value;
      const folderInput = els.selectionFolderName;
      if (state.selection.mode === "folder") {
        folderInput.disabled = false;
      } else {
        folderInput.disabled = true;
      }
    });

    els.selectionFolderName.addEventListener("input", () => {
      state.selection.folderName = els.selectionFolderName.value;
    });

    els.moveDownload.addEventListener("click", async () => {
      const paths = Array.from(state.selection.paths);
      if (!paths.length) return;
      const folderName = els.moveFolderName.value.trim();
      if (!folderName) {
        showToast("indiquez un nom de dossier de destination", "error", 4000);
        return;
      }
      try {
        const data = await api("/api/move-selection", {
          method: "POST",
          body: { paths, folder_name: folderName },
        });
        showToast(
          `${data.moved} image(s) deplacee(s) vers « ${data.folder} »`,
          "success",
          5000
        );
        state.selection.paths.clear();
        updateSelectionBar();
        updateMoveBar();
        await loadState();
      } catch (error) {
        showToast(error.message, "error", 6000);
      }
    });

    els.emptyAction.addEventListener("click", () => {
      if (state.emptyMode === "filter") {
        els.imageFilter.value = "";
        state.filter = "";
        state.pagination.page = 1;
        loadImages();
        els.imageFilter.focus();
      } else if (state.emptyMode === "retry") {
        loadImages();
      } else {
        els.searchInput.focus();
        els.searchInput.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    });

    els.gallery.addEventListener("click", (event) => {
      const checkbox = event.target.closest(".card-checkbox");
      if (checkbox) {
        event.stopPropagation();
        const path = checkbox.dataset.path;
        if (state.selection.paths.has(path)) {
          state.selection.paths.delete(path);
        } else {
          state.selection.paths.add(path);
        }
        checkbox.checked = state.selection.paths.has(path);
        updateSelectionBar();
        return;
      }
      if (event.target.closest("a.card-action")) return;
      const card = event.target.closest(".card");
      if (!card) return;
      const deleteButton = event.target.closest('[data-action="delete"]');
      if (deleteButton) {
        deleteImage(card.dataset.path);
        return;
      }
      if (event.target.closest(".card-media") || event.target.closest('[data-action="view"]')) {
        openLightbox(card.dataset.path);
      }
    });

    els.lightboxClose.addEventListener("click", closeLightbox);
    els.lightboxPrev.addEventListener("click", () => stepLightbox(-1));
    els.lightboxNext.addEventListener("click", () => stepLightbox(1));
    els.lightboxDelete.addEventListener("click", () => {
      const path = els.lightboxDelete.dataset.path;
      if (path) deleteImage(path);
    });
    $$("[data-close-lightbox]").forEach((element) =>
      element.addEventListener("click", closeLightbox)
    );

    els.jobClose.addEventListener("click", () => {
      state.jobPanelHidden = true;
      els.jobPanel.hidden = true;
    });

    els.jobCancel.addEventListener("click", async () => {
      if (!state.jobId) return;
      try {
        window.clearTimeout(state.pollTimer);
        await api(`/api/jobs/${encodeURIComponent(state.jobId)}/cancel`, {
          method: "POST",
        });
        state.jobId = null;
        state.jobStatus = null;
        state.jobPanelHidden = true;
        els.jobPanel.hidden = true;
        els.searchBtn.disabled = false;
        els.searchBtn.innerHTML = `<svg class="icon"><use href="#icon-sparkles"/></svg><span>Rechercher</span>`;
        showToast("Recherche annulee", "info", 3000);
      } catch (error) {
        showToast(error.message, "error", 6000);
      }
    });

    els.jobResume.addEventListener("click", async () => {
      if (!state.jobId) return;
      try {
        window.clearTimeout(state.pollTimer);
        const data = await api(`/api/jobs/${encodeURIComponent(state.jobId)}/resume`, {
          method: "POST",
        });
        attachJob(data.job);
        showToast("Reprise du telechargement", "info", 3000);
      } catch (error) {
        showToast(error.message, "error", 6000);
      }
    });

    document.addEventListener("click", (event) => {
      const closeButton = event.target.closest("[data-close-dialog]");
      if (closeButton) {
        const dialog = document.getElementById(closeButton.dataset.closeDialog);
        if (dialog) dialog.close();
      }
    });

    $$("dialog").forEach((dialog) => {
      dialog.addEventListener("click", (event) => {
        if (event.target === dialog) dialog.close("cancel");
      });
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        if (!els.lightbox.hidden) {
          closeLightbox();
          return;
        }
        if (document.body.classList.contains("sidebar-open")) {
          setSidebar(false);
          return;
        }
      }

      if (!els.lightbox.hidden) {
        if (event.key === "ArrowLeft") {
          event.preventDefault();
          stepLightbox(-1);
        } else if (event.key === "ArrowRight") {
          event.preventDefault();
          stepLightbox(1);
        }
        return;
      }

      const target = event.target;
      const typing =
        target instanceof HTMLElement &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable);

      if (!typing && !document.querySelector("dialog[open]")) {
        if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "a") {
          if (state.rendered.length) {
            event.preventDefault();
            state.selection.paths = new Set(state.rendered.map((item) => item.path));
            $$(".card-checkbox").forEach((cb) => {
              cb.checked = true;
            });
            updateSelectionBar();
          }
          return;
        }
        if (event.key === "Delete" && state.selection.paths.size) {
          event.preventDefault();
          deleteSelection();
          return;
        }
        if (event.key === " " && state.rendered.length) {
          const focusedCard = document.activeElement?.closest?.(".card");
          const path = focusedCard?.dataset.path || state.rendered[0].path;
          if (path) {
            event.preventDefault();
            openLightbox(path);
          }
          return;
        }
      }
      if (
        !typing &&
        (event.key === "/" || ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k")) &&
        !document.querySelector("dialog[open]")
      ) {
        event.preventDefault();
        els.searchInput.focus();
        els.searchInput.select();
      }
    });

    window.addEventListener("resize", () => {
      if (window.innerWidth > 960) setSidebar(false);
    });
  }

  /* ------------------------------------------------------------
     Lazy loading des miniatures
     ------------------------------------------------------------ */

  let lazyObserver = null;

  function initLazyLoading() {
    if (!window.IntersectionObserver) return;
    lazyObserver = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          const img = entry.target;
          if (img.dataset.src) {
            img.src = img.dataset.src;
            img.removeAttribute("data-src");
            lazyObserver.unobserve(img);
            img.addEventListener(
              "load",
              () => img.classList.add("loaded"),
              { once: true }
            );
            img.addEventListener(
              "error",
              () => img.classList.add("loaded"),
              { once: true }
            );
          }
        }
      },
      { rootMargin: "200px", threshold: 0 }
    );
  }

  function observeLazyImages() {
    if (!lazyObserver) return;
    $$(".lazy-thumb").forEach((img) => {
      if (!img.src || img.src.includes("data:")) {
        lazyObserver.observe(img);
      }
    });
    $$(".progressive-img").forEach((img) => {
      if (img.complete && img.src && !img.src.includes("data:")) {
        img.classList.add("loaded");
      } else if (!img.classList.contains("loaded")) {
        img.addEventListener(
          "load",
          () => img.classList.add("loaded"),
          { once: true }
        );
        img.addEventListener(
          "error",
          () => img.classList.add("loaded"),
          { once: true }
        );
      }
    });
  }

  /* ------------------------------------------------------------
     Démarrage
     ------------------------------------------------------------ */

  async function init() {
    cacheElements();
    initTheme();
    bindEvents();
    initLazyLoading();
    initVirtualScroll();
    loadHistory();
    renderHistory();
    let savedView = "grid";
    try {
      savedView = localStorage.getItem(VIEW_KEY) || "grid";
    } catch {
      savedView = "grid";
    }
    applyView(savedView);

    try {
      const data = await loadState();
      const saved = (() => {
        try {
          return localStorage.getItem(FOLDER_KEY) || "";
        } catch {
          return "";
        }
      })();
      const initialFolder = data.folders.some((folder) => folder.name === saved) ? saved : "";
      state.currentFolder = initialFolder;
      updateActiveFolder();
      els.searchFolder.value = "";

      if (data.active_job) {
        attachJob(data.active_job);
      } else if (Array.isArray(data.interrupted_jobs) && data.interrupted_jobs.length) {
        attachJob(data.interrupted_jobs[0]);
        showToast(
          "Une recherche a été interrompue par l'arrêt du serveur : vous pouvez la reprendre.",
          "info",
          8000
        );
      }
      await loadImages();
    } catch (error) {
      showGalleryLoading();
      els.galleryLoading.hidden = true;
      renderGallery(error.message || "Impossible de joindre le serveur.");
      showToast(error.message || "Impossible de joindre le serveur.", "error", 7000);
    }
  }

  init();
  updateSourceUI();
})();
