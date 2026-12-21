const CONVERSATION_STORAGE_KEY = "gemini-chat-conversations";
const CONVERSATIONS_URL = "/api/conversations";

async function conversationRequest(path = "", options = {}) {
  const response = await fetch(CONVERSATIONS_URL + path, {
    ...options,
    headers: { "Content-Type": "application/json", "X-RAG-Browser": "1" },
  });
  if (response.status === 401) {
    throw new Error("Phiên đăng nhập đã hết hạn.");
  }
  if (!response.ok) {
    const error = await response.json();
    throw new Error(typeof error.detail === "string" ? error.detail : `HTTP ${response.status}`);
  }
  return response.status === 204 ? null : response.json();
}

export function initializeConversationLibrary({
  state,
  sendButton,
  promptInput,
  renderConversation,
  closeSidebar,
  signedIn,
}) {
  const savedConversationsList = document.querySelector("#saved-conversations");
  const deleteConversationButton = document.querySelector("#delete-conversation");
  const deleteAllConversationsButton = document.querySelector("#delete-all-conversations");
  const importButton = document.querySelector("#import-conversations");
  const storageStatus = document.querySelector("#storage-status");

  function setStorageStatus(message, isError = false) {
    storageStatus.textContent = message;
    storageStatus.classList.toggle("error", isError);
  }

  function refreshSavedConversations() {
    savedConversationsList.replaceChildren();
    if (!state.savedConversations.length) {
      const emptyItem = document.createElement("p");
      emptyItem.className = "history-empty";
      emptyItem.textContent = signedIn
        ? "Các cuộc trò chuyện của bạn sẽ xuất hiện ở đây."
        : "Lịch sử trò chuyện được lưu trên trình duyệt này.";
      savedConversationsList.append(emptyItem);
    }

    [...state.savedConversations]
      .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt))
      .forEach((item) => {
        const listItem = document.createElement("div");
        listItem.className = "conversation-row";
        listItem.setAttribute("role", "listitem");
        const button = document.createElement("button");
        button.className = "conversation-item";
        button.type = "button";
        button.dataset.conversationId = item.id;
        button.disabled = sendButton.disabled;
        if (item.id === state.currentConversationId) button.setAttribute("aria-current", "true");

        const title = document.createElement("span");
        title.className = "conversation-title";
        title.textContent = item.title;
        const updatedAt = document.createElement("span");
        updatedAt.className = "conversation-date";
        updatedAt.textContent = new Date(item.updatedAt).toLocaleString("vi-VN", {
          dateStyle: "short",
          timeStyle: "short",
        });
        const deleteButton = document.createElement("button");
        deleteButton.className = "conversation-delete";
        deleteButton.type = "button";
        deleteButton.dataset.deleteConversationId = item.id;
        deleteButton.disabled = sendButton.disabled;
        deleteButton.title = "Xóa cuộc trò chuyện";
        deleteButton.setAttribute("aria-label", `Xóa cuộc trò chuyện “${item.title}”`);
        deleteButton.textContent = "×";
        button.append(title, updatedAt);
        listItem.append(button, deleteButton);
        savedConversationsList.append(listItem);
      });
    importButton.disabled = sendButton.disabled;
    deleteConversationButton.disabled = !state.currentConversationId || sendButton.disabled;
    deleteAllConversationsButton.disabled = !state.savedConversations.length || sendButton.disabled;
  }

  function parseLocalConversations(stored) {
    const parsed = JSON.parse(stored);
    if (!Array.isArray(parsed)) {
      throw new Error("Dữ liệu cuộc trò chuyện không đúng định dạng.");
    }
    const valid = parsed.filter((item) => (
      item
      && typeof item.id === "string"
      && typeof item.title === "string"
      && typeof item.createdAt === "string"
      && typeof item.updatedAt === "string"
      && Array.isArray(item.messages)
      && item.messages.every((message) => (
        message
        && ["user", "assistant"].includes(message.role)
        && typeof message.content === "string"
        && (message.systemData === undefined || typeof message.systemData === "string")
        && (message.searchQuery === undefined || typeof message.searchQuery === "string")
        && (message.searchAction === undefined || typeof message.searchAction === "string")
        && (
          message.searchTimings === undefined
          || (
            message.searchTimings
            && typeof message.searchTimings === "object"
            && !Array.isArray(message.searchTimings)
            && Object.values(message.searchTimings).every((duration) => (
              typeof duration === "number" && Number.isFinite(duration) && duration >= 0
            ))
          )
        )
        && (
          message.chatTimings === undefined
          || (
            message.chatTimings
            && typeof message.chatTimings === "object"
            && !Array.isArray(message.chatTimings)
            && Object.values(message.chatTimings).every((duration) => (
              typeof duration === "number" && Number.isFinite(duration) && duration >= 0
            ))
          )
        )
        && (message.searchCacheHit === undefined || typeof message.searchCacheHit === "boolean")
        && (message.searchCacheCosineScore === undefined || (
          typeof message.searchCacheCosineScore === "number"
          && Number.isFinite(message.searchCacheCosineScore)
        ))
        && (message.searchCachedQuery === undefined || typeof message.searchCachedQuery === "string")
        && (message.searchTotalChunks === undefined || (
          Number.isInteger(message.searchTotalChunks)
          && message.searchTotalChunks >= 0
        ))
        && (message.scrapedPageCount === undefined || (
          Number.isInteger(message.scrapedPageCount)
          && message.scrapedPageCount >= 0
        ))
        && (message.responseDurationSeconds === undefined || (
          typeof message.responseDurationSeconds === "number"
          && Number.isFinite(message.responseDurationSeconds)
          && message.responseDurationSeconds >= 0
        ))
        && (
          message.searchResults === undefined
          || (
            Array.isArray(message.searchResults)
            && message.searchResults.every((result) => (
              result
              && typeof result.text === "string"
              && result.metadata
              && typeof result.metadata === "object"
              && !Array.isArray(result.metadata)
              && typeof result.relevance_score === "number"
              && Number.isFinite(result.relevance_score)
            ))
          )
        )
      ))
    ));
    if (valid.length !== parsed.length) {
      throw new Error("Một số hội thoại trên trình duyệt không hợp lệ.");
    }
    return valid;
  }

  function readLocalConversations() {
    return parseLocalConversations(localStorage.getItem(CONVERSATION_STORAGE_KEY) ?? "[]");
  }

  async function loadSavedConversations() {
    state.savedConversations = signedIn ? await conversationRequest() : readLocalConversations();
    refreshSavedConversations();
  }

  try {
    importButton.hidden = !signedIn || !localStorage.getItem(CONVERSATION_STORAGE_KEY);
  } catch {
    importButton.hidden = true;
  }

  importButton.addEventListener("click", async () => {
    if (sendButton.disabled) return;
    if (!window.confirm("Nhập lịch sử trên trình duyệt này vào tài khoản đang đăng nhập?")) return;
    sendButton.disabled = true;
    refreshSavedConversations();
    try {
      const stored = localStorage.getItem(CONVERSATION_STORAGE_KEY);
      if (!stored) return;
      await conversationRequest("/import", {
        method: "POST",
        body: JSON.stringify(parseLocalConversations(stored)),
      });
      await loadSavedConversations();
      if (localStorage.getItem(CONVERSATION_STORAGE_KEY) === stored) {
        localStorage.removeItem(CONVERSATION_STORAGE_KEY);
        importButton.hidden = true;
      }
      setStorageStatus("Đã nhập lịch sử vào tài khoản.");
    } catch (error) {
      setStorageStatus(`Không thể nhập lịch sử: ${error.message}`, true);
    } finally {
      sendButton.disabled = false;
      refreshSavedConversations();
    }
  });

  async function persistCurrentConversation() {
    if (!state.history.length || !state.currentConversationId) return true;

    await initialLoad;
    try {
      if (!signedIn) state.savedConversations = readLocalConversations();
      const existing = state.savedConversations.find((item) => item.id === state.currentConversationId);
      const firstUserMessage = state.history.find((message) => message.role === "user");
      const title = existing?.title
        || firstUserMessage?.content?.replace(/\s+/g, " ").slice(0, 60)
        || "Cuộc trò chuyện mới";
      const conversationData = {
        id: state.currentConversationId,
        title,
        version: existing?.version ?? 0,
        messages: state.history.map(({
          role,
          content,
          status,
          systemData,
          searchQuery,
          searchAction,
          searchResults,
          searchTimings,
          chatTimings,
          searchCacheHit,
          searchCacheCosineScore,
          searchCachedQuery,
          searchTotalChunks,
          scrapedPageCount,
          responseDurationSeconds,
        }) => ({
          role,
          content,
          ...(["success", "fail"].includes(status) ? { status } : {}),
          ...(typeof systemData === "string" ? { systemData } : {}),
          ...(typeof searchQuery === "string" ? { searchQuery } : {}),
          ...(typeof searchAction === "string" ? { searchAction } : {}),
          ...(Array.isArray(searchResults) ? { searchResults } : {}),
          ...(searchTimings && typeof searchTimings === "object" ? { searchTimings } : {}),
          ...(chatTimings && typeof chatTimings === "object" ? { chatTimings } : {}),
          ...(typeof searchCacheHit === "boolean" ? { searchCacheHit } : {}),
          ...(typeof searchCacheCosineScore === "number" ? { searchCacheCosineScore } : {}),
          ...(typeof searchCachedQuery === "string" ? { searchCachedQuery } : {}),
          ...(Number.isInteger(searchTotalChunks) && searchTotalChunks >= 0
            ? { searchTotalChunks }
            : {}),
          ...(Number.isInteger(scrapedPageCount) && scrapedPageCount >= 0
            ? { scrapedPageCount }
            : {}),
          ...(typeof responseDurationSeconds === "number"
            && Number.isFinite(responseDurationSeconds)
            && responseDurationSeconds >= 0
            ? { responseDurationSeconds }
            : {}),
        })),
      };
      const now = new Date().toISOString();
      const saved = signedIn
        ? await conversationRequest(`/${encodeURIComponent(conversationData.id)}`, {
          method: "PUT",
          body: JSON.stringify(conversationData),
        })
        : { ...conversationData, createdAt: existing?.createdAt ?? now, updatedAt: now };
      const conversations = [
        ...state.savedConversations.filter((item) => item.id !== saved.id),
        saved,
      ];
      if (!signedIn) {
        localStorage.setItem(CONVERSATION_STORAGE_KEY, JSON.stringify(conversations));
      }
      state.savedConversations = conversations;
      refreshSavedConversations();
      setStorageStatus(signedIn ? "Đã lưu vào tài khoản." : "Đã lưu trên trình duyệt này.");
      return true;
    } catch (error) {
      setStorageStatus(`Không thể lưu hội thoại: ${error.message}`, true);
      return false;
    }
  }

  function createConversationId() {
    if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
      return crypto.randomUUID();
    }
    return `${Date.now()}-${Math.random().toString(36).slice(2)}`;
  }

  function startNewConversation() {
    if (sendButton.disabled) return;
    state.currentConversationId = null;
    renderConversation([]);
    refreshSavedConversations();
    setStorageStatus("");
    promptInput.focus();
    closeSidebar();
  }

  async function deleteSavedConversation(conversationId) {
    const selected = state.savedConversations.find((item) => item.id === conversationId);
    if (!selected || sendButton.disabled) return;
    if (!window.confirm(`Xóa cuộc trò chuyện "${selected.title}"?`)) return;

    sendButton.disabled = true;
    refreshSavedConversations();
    try {
      if (signedIn) {
        await conversationRequest(
          `/${encodeURIComponent(conversationId)}?version=${selected.version}`, { method: "DELETE" },
        );
      }
      const conversations = (signedIn ? state.savedConversations : readLocalConversations())
        .filter((item) => item.id !== conversationId);
      if (!signedIn) {
        if (conversations.length) {
          localStorage.setItem(CONVERSATION_STORAGE_KEY, JSON.stringify(conversations));
        } else {
          localStorage.removeItem(CONVERSATION_STORAGE_KEY);
        }
      }
      state.savedConversations = conversations;
      if (conversationId === state.currentConversationId) {
        state.currentConversationId = null;
        renderConversation([]);
        promptInput.focus();
        closeSidebar();
      }
      refreshSavedConversations();
      setStorageStatus("Đã xóa cuộc trò chuyện.");
    } catch (error) {
      setStorageStatus(`Không thể xóa hội thoại: ${error.message}`, true);
    } finally {
      sendButton.disabled = false;
      refreshSavedConversations();
    }
  }

  document.querySelector("#clear").addEventListener("click", startNewConversation);
  savedConversationsList.addEventListener("click", (event) => {
    const deleteButton = event.target.closest("[data-delete-conversation-id]");
    if (deleteButton) {
      deleteSavedConversation(deleteButton.dataset.deleteConversationId);
      return;
    }

    const button = event.target.closest("[data-conversation-id]");
    if (!button || sendButton.disabled) return;
    const selected = state.savedConversations.find((item) => item.id === button.dataset.conversationId);
    if (!selected) {
      return;
    }
    state.currentConversationId = selected.id;
    renderConversation(selected.messages);
    refreshSavedConversations();
    setStorageStatus("");
    closeSidebar();
  });

  savedConversationsList.addEventListener("contextmenu", (event) => {
    const button = event.target.closest("[data-conversation-id]");
    if (!button || sendButton.disabled) return;
    event.preventDefault();
    deleteSavedConversation(button.dataset.conversationId);
  });

  deleteConversationButton.addEventListener("click", () => {
    if (!state.currentConversationId) return;
    deleteSavedConversation(state.currentConversationId);
  });

  deleteAllConversationsButton.addEventListener("click", async () => {
    if (sendButton.disabled || !state.savedConversations.length) return;
    const location = signedIn ? "trong tài khoản này" : "trên trình duyệt này";
    if (!window.confirm(`Xóa vĩnh viễn toàn bộ cuộc trò chuyện đã lưu ${location}?`)) return;

    sendButton.disabled = true;
    refreshSavedConversations();
    try {
      if (signedIn) await conversationRequest("", { method: "DELETE" });
      else localStorage.removeItem(CONVERSATION_STORAGE_KEY);
      state.savedConversations = [];
      state.currentConversationId = null;
      renderConversation([]);
      setStorageStatus("Đã xóa toàn bộ lịch sử trò chuyện.");
    } catch (error) {
      setStorageStatus(`Không thể xóa lịch sử: ${error.message}`, true);
    } finally {
      sendButton.disabled = false;
      refreshSavedConversations();
    }
  });

  const initialLoad = loadSavedConversations().catch((error) => {
    refreshSavedConversations();
    setStorageStatus(`Không thể tải lịch sử: ${error.message}`, true);
  });
  return {
    createConversationId,
    persistCurrentConversation,
    refreshSavedConversations,
    setStorageStatus,
    startNewConversation,
  };
}
