const STORAGE_KEY = "gemini-chat-web-search-settings";
const DEFAULTS_URL = "/api/web-search-defaults";

async function defaultsRequest(method = "GET", defaults) {
  const response = await fetch(DEFAULTS_URL, {
    method,
    headers: { "Content-Type": "application/json", "X-RAG-Browser": "1" },
    body: defaults ? JSON.stringify(defaults) : undefined,
  });
  if (response.status === 401) window.location.replace("/login");
  if (!response.ok) {
    const { detail } = await response.json();
    throw new Error(typeof detail === "string" ? detail : "Không thể tải hoặc lưu mặc định chung.");
  }
  return response.json();
}

export function initializeSettings({ signedIn }) {
  const toggle = document.querySelector("#settings-toggle");
  const dialog = document.querySelector("#settings-dialog");
  const form = document.querySelector("#settings-form");
  const title = document.querySelector("#settings-title");
  const save = document.querySelector("#settings-save");
  const reset = document.querySelector("#settings-reset");
  const editDefaults = document.querySelector("#settings-edit-defaults");
  const status = document.querySelector("#settings-status");
  const fields = [
    ["web_search_enabled", "web-search-enabled", "enabled"],
    ["max_web_pages", "web-search-max-pages", "maxPages"],
    ["pre_rerank_count", "pre-rerank-count", "preRerankCount"],
    ["result_count", "result-count", "resultCount"],
    ["use_cross_encoder", "cross-encoder-enabled", "useCrossEncoder"],
    ["cache_lookup_enabled", "cache-lookup-enabled", "cacheLookupEnabled"],
    ["cache_candidate_count", "cache-candidate-count", "cacheCandidateCount"],
    ["cache_write_enabled", "cache-write-enabled", "cacheWriteEnabled"],
  ].map(([name, id, storedName]) => ({ name, input: document.getElementById(id), storedName }));
  const inputs = Object.fromEntries(fields.map(({ name, input }) => [name, input]));
  const personalFields = fields.filter(({ name }) =>
    name === "web_search_enabled" || name === "use_cross_encoder");
  const adminFields = fields.filter((field) => !personalFields.includes(field));
  const editableFields = () => preferences?.can_edit ? fields : personalFields;
  let overrides = {};
  let preferences;
  let loading;
  let editingDefaults = false;

  try {
    const stored = JSON.parse(localStorage.getItem(STORAGE_KEY));
    for (const { name, input, storedName } of fields) {
      const value = stored?.[storedName];
      if (input.type === "checkbox" ? typeof value === "boolean"
        : Number.isInteger(value) && value >= 1 && value <= 50) {
        overrides[name] = value;
      }
    }
  } catch {
    // Default settings apply when browser storage is unavailable.
  }

  function effectiveSettings() {
    const values = { ...preferences.defaults };
    for (const { name } of editableFields()) {
      if (name in overrides) values[name] = overrides[name];
    }
    if (!signedIn) {
      values.cache_lookup_enabled = false;
      values.cache_write_enabled = false;
    }
    return values;
  }

  function syncDisabledState() {
    const webEnabled = inputs.web_search_enabled.checked;
    for (const { name, input } of fields) {
      input.disabled = !editingDefaults && name !== "web_search_enabled" && (
        (!webEnabled && (preferences?.can_edit || name !== "use_cross_encoder"))
        || (name === "pre_rerank_count" && !inputs.use_cross_encoder.checked)
        || (name === "cache_candidate_count" && !inputs.cache_lookup_enabled.checked)
      );
    }
  }

  function render() {
    const values = editingDefaults ? preferences.defaults : effectiveSettings();
    for (const { name, input } of fields) {
      if (input.type === "checkbox") input.checked = values[name];
      else input.value = values[name];
    }
    for (const { input } of adminFields) {
      input.closest("label").style.display = preferences.can_edit ? "" : "none";
    }
    title.textContent = editingDefaults ? "Mặc định tìm kiếm web" : "Cài đặt web";
    editDefaults.hidden = !preferences.can_edit;
    editDefaults.textContent = editingDefaults ? "Về cài đặt cá nhân" : "Sửa mặc định chung";
    reset.hidden = !preferences.can_edit || editingDefaults || !Object.keys(overrides).length;
    save.textContent = editingDefaults ? "Lưu mặc định chung" : "Lưu cài đặt";
    syncDisabledState();
  }

  function loadDefaults() {
    loading ??= defaultsRequest().then((result) => { preferences = result; })
      .finally(() => { loading = undefined; });
    return loading;
  }

  function saveOverrides() {
    try {
      if (!Object.keys(overrides).length) localStorage.removeItem(STORAGE_KEY);
      else {
        const stored = Object.fromEntries(fields.map(({ name, storedName }) => [storedName, overrides[name]]));
        localStorage.setItem(STORAGE_KEY, JSON.stringify(stored));
      }
    } catch {
      // Keep the choice for this page even if browser storage is unavailable.
    }
  }

  function closeSettings() {
    dialog.close();
  }

  loadDefaults().catch(() => {});

  toggle.addEventListener("click", async () => {
    editingDefaults = false;
    for (const { input } of adminFields) input.closest("label").style.display = "none";
    dialog.showModal();
    save.disabled = true;
    reset.hidden = true;
    editDefaults.hidden = true;
    status.textContent = "Đang tải cài đặt…";
    try {
      await loadDefaults();
      render();
      status.textContent = "";
      save.disabled = false;
    } catch (error) {
      status.textContent = error.message;
    }
  });

  form.addEventListener("change", syncDisabledState);
  form.addEventListener("submit", (event) => event.preventDefault());
  document.querySelector("#settings-close").addEventListener("click", closeSettings);
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) closeSettings();
  });

  editDefaults.addEventListener("click", () => {
    if (!preferences?.can_edit) return;
    editingDefaults = !editingDefaults;
    status.textContent = "";
    render();
  });

  reset.addEventListener("click", () => {
    if (!preferences?.can_edit) return;
    overrides = {};
    saveOverrides();
    render();
    status.textContent = "Đang dùng mặc định chung.";
  });

  save.addEventListener("click", async () => {
    if (!preferences) return;
    const fallback = editingDefaults ? preferences.defaults : effectiveSettings();
    const values = Object.fromEntries(editableFields().map(({ name, input }) => [
      name, input.type === "checkbox" ? input.checked
        : Math.min(50, Math.max(1, Number.parseInt(input.value, 10) || fallback[name])),
    ]));
    if (!editingDefaults) {
      overrides = { ...overrides, ...values };
      saveOverrides();
      closeSettings();
      return;
    }
    save.disabled = true;
    editDefaults.disabled = true;
    toggle.disabled = true;
    try {
      preferences = await defaultsRequest("PUT", values);
      render();
      status.textContent = "Đã lưu mặc định chung.";
    } catch (error) {
      status.textContent = error.message;
    } finally {
      save.disabled = false;
      editDefaults.disabled = false;
      toggle.disabled = false;
    }
  });

  return {
    async getRequestSettings() {
      if (!preferences) await loadDefaults();
      return effectiveSettings();
    },
  };
}
