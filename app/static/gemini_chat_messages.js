import { renderMarkdown } from "./gemini_chat_markdown.js?v=28";

export function createMessageView({
  conversation,
  emptyState,
  history,
  canEditMessage,
  onEditMessage,
  updateConversationNavigation,
  scrollConversationToBottom,
}) {
  function normalizeAssistantMessage(content) {
    try {
      const payload = JSON.parse(content);
      if (
        payload
        && typeof payload === "object"
        && !Array.isArray(payload)
        && payload.action === "answer"
        && typeof payload.answer === "string"
        && payload.answer.trim()
      ) {
        return payload.answer;
      }
    } catch {
      // Regular assistant messages are not JSON.
    }
    return content;
  }

  function addSystemData(
    bubble,
    systemData,
    searchQuery,
    searchAction,
    searchResults,
    searchTimings,
    searchCacheHit,
    searchCacheCosineScore,
    searchCachedQuery,
    chatTimings,
    searchTotalChunks,
    scrapedPageCount,
    status,
  ) {
    const hasSearchQuery = typeof searchQuery === "string" && searchQuery.trim();
    const hasSearchAction = typeof searchAction === "string" && searchAction.trim();
    const hasSystemData = typeof systemData === "string" && systemData.trim();
    const hasSearchTotalChunks = Number.isInteger(searchTotalChunks) && searchTotalChunks >= 0;
    const hasScrapedPageCount = Number.isInteger(scrapedPageCount) && scrapedPageCount >= 0;
    const validSearchTimings = searchTimings && typeof searchTimings === "object" && !Array.isArray(searchTimings)
      ? searchTimings
      : null;
    const validSearchResults = Array.isArray(searchResults)
      ? searchResults.filter((result) => (
        result
        && typeof result.text === "string"
        && result.metadata
        && typeof result.metadata === "object"
        && !Array.isArray(result.metadata)
        && typeof result.relevance_score === "number"
        && Number.isFinite(result.relevance_score)
      ))
      : [];
    if (
      !hasSearchQuery
      && !hasSearchAction
      && !hasSystemData
      && !hasSearchTotalChunks
      && !hasScrapedPageCount
      && !validSearchResults.length
      && !validSearchTimings
      && !chatTimings
    ) return;

    const details = document.createElement("details");
    details.className = "system-data";
    const summary = document.createElement("summary");
    const hasSearchData = hasSearchQuery || hasSystemData || validSearchResults.length > 0;
    summary.textContent = hasSearchData
      ? "Truy vấn và dữ liệu tìm kiếm"
      : "Thời gian xử lý";
    details.append(summary);
    if (hasSearchData && (status === "success" || status === "fail")) {
      const label = document.createElement("p");
      label.className = "system-data-label";
      label.textContent = `Trạng thái ${status}`;
      details.append(label);
    }
    if (hasSearchAction) {
      const actionLabel = document.createElement("p");
      actionLabel.className = "system-search-query-label";
      actionLabel.textContent = "JSON do AI tạo";
      const actionCode = document.createElement("pre");
      actionCode.className = "system-search-action";
      const actionContent = document.createElement("code");
      actionContent.textContent = searchAction;
      actionCode.append(actionContent);
      details.append(actionLabel, actionCode);
    }
    if (hasSearchQuery) {
      const queryLabel = document.createElement("p");
      queryLabel.className = "system-search-query-label";
      queryLabel.textContent = "Truy vấn AI gửi đi";
      const query = document.createElement("p");
      query.className = "system-search-query";
      query.textContent = searchQuery;
      details.append(queryLabel, query);
    }
    if (hasScrapedPageCount) {
      const scrapedCount = document.createElement("p");
      scrapedCount.className = "system-search-query";
      scrapedCount.textContent = `Số trang đã cào thành công: ${scrapedPageCount.toLocaleString("vi-VN")}`;
      details.append(scrapedCount);
    }
    if (hasSearchTotalChunks) {
      const chunkCount = document.createElement("p");
      chunkCount.className = "system-search-query";
      chunkCount.textContent = `Số đoạn sau khi chia nhỏ: ${searchTotalChunks.toLocaleString("vi-VN")}`;
      details.append(chunkCount);
    }
    if (chatTimings && typeof chatTimings === "object" && !Array.isArray(chatTimings)) {
      const chatTimingLabels = [
        ["action_generation_seconds", "Groq: phân tích yêu cầu"],
        ["rag_total_seconds", "Toàn bộ bước RAG"],
        ["answer_generation_seconds", "Groq: tạo câu trả lời"],
        ["server_total_seconds", "Tổng thời gian backend"],
      ];
      const rows = chatTimingLabels.filter(([key]) => (
        typeof chatTimings[key] === "number"
        && Number.isFinite(chatTimings[key])
        && chatTimings[key] >= 0
      ));
      if (rows.length) {
        const timingPanel = document.createElement("section");
        timingPanel.className = "chat-timings";
        timingPanel.setAttribute("aria-label", "Thời gian các bước phản hồi AI");
        const timingHeading = document.createElement("p");
        timingHeading.className = "system-data-label";
        timingHeading.textContent = "Thời gian phản hồi trên máy chủ";
        const timingList = document.createElement("ul");
        timingList.className = "search-timings-list";
        rows.forEach(([key, label]) => {
          const item = document.createElement("li");
          const step = document.createElement("span");
          step.textContent = label;
          const duration = document.createElement("span");
          const seconds = chatTimings[key];
          duration.textContent = seconds < 1
            ? `${(seconds * 1000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} ms`
            : `${seconds.toLocaleString("vi-VN", { minimumFractionDigits: 3, maximumFractionDigits: 3 })} giây`;
          item.append(step, duration);
          timingList.append(item);
        });
        timingPanel.append(timingHeading, timingList);
        details.append(timingPanel);
      }
    }
    if (validSearchTimings) {
      const timingLabels = [
        ["cache_cosine_seconds", "Kiểm tra cache bằng cosine"],
        ["cache_cross_encoder_seconds", "Kiểm tra cache bằng Cross-Encoder"],
        ["search_seconds", "Tìm kiếm web"],
        ["scrape_seconds", "Thu thập nội dung trang"],
        ["chunk_seconds", "Chia văn bản thành đoạn"],
        ["embedding_seconds", "Tạo embedding"],
        ["ranking_seconds", "Xếp hạng kết quả"],
        ["storage_seconds", "Lưu vào vector store"],
      ];
      const rows = timingLabels.filter(([key]) => (
        typeof validSearchTimings[key] === "number"
        && Number.isFinite(validSearchTimings[key])
        && validSearchTimings[key] >= 0
      ));
      if (rows.length) {
        const timingPanel = document.createElement("section");
        timingPanel.className = "search-timings";
        timingPanel.setAttribute("aria-label", "Thời gian từng bước xử lý RAG");
        const timingHeading = document.createElement("p");
        timingHeading.className = "system-data-label";
        timingHeading.textContent = "Thời gian xử lý RAG";
        const timingList = document.createElement("ul");
        timingList.className = "search-timings-list";
        rows.forEach(([key, label]) => {
          const item = document.createElement("li");
          const step = document.createElement("span");
          step.textContent = label;
          const duration = document.createElement("span");
          const seconds = validSearchTimings[key];
          duration.textContent = seconds < 1
            ? `${(seconds * 1000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} ms`
            : `${seconds.toLocaleString("vi-VN", { minimumFractionDigits: 3, maximumFractionDigits: 3 })} giây`;
          item.append(step, duration);
          timingList.append(item);
        });
        timingPanel.append(timingHeading, timingList);
        if (typeof searchCacheHit === "boolean") {
          const cacheStatus = document.createElement("p");
          cacheStatus.className = "search-cache-status";
          cacheStatus.textContent = searchCacheHit
            ? "Kết quả được lấy từ bộ nhớ đệm."
            : "Không dùng kết quả có sẵn trong bộ nhớ đệm.";
          timingPanel.append(cacheStatus);
        }
        if (
          typeof searchCacheCosineScore === "number"
          && Number.isFinite(searchCacheCosineScore)
        ) {
          const cosineStatus = document.createElement("p");
          cosineStatus.className = "search-cache-status";
          cosineStatus.textContent = `Điểm cosine giữa hai truy vấn: ${searchCacheCosineScore.toLocaleString("vi-VN", {
            minimumFractionDigits: 4,
            maximumFractionDigits: 4,
          })}`;
          timingPanel.append(cosineStatus);
          if (typeof searchCachedQuery === "string" && searchCachedQuery.trim()) {
            const cachedQuery = document.createElement("p");
            cachedQuery.className = "search-cache-status";
            cachedQuery.textContent = `Truy vấn cache gần nhất: ${searchCachedQuery}`;
            timingPanel.append(cachedQuery);
          }
        }
        details.append(timingPanel);
      }
    }
    const content = document.createElement("div");
    content.className = "system-data-content";
    if (hasSystemData) {
      const dataLabel = document.createElement("p");
      dataLabel.className = "system-data-label";
      dataLabel.textContent = "Dữ liệu hệ thống cung cấp";
      renderMarkdown(content, systemData);
      details.append(dataLabel, content);
    }
    bubble.append(details);
  }

  function addEditButton(label, bubble, content, index) {
    const edit = document.createElement("button");
    edit.type = "button";
    edit.className = "message-edit";
    edit.textContent = "Chỉnh sửa";
    edit.addEventListener("click", () => {
      if (!canEditMessage()) return;
      const form = document.createElement("form");
      form.className = "message-edit-form";
      const input = document.createElement("textarea");
      input.setAttribute("aria-label", "Nội dung tin nhắn");
      input.rows = 3;
      input.value = content;
      const actions = document.createElement("div");
      const cancel = document.createElement("button");
      cancel.type = "button";
      cancel.textContent = "Hủy";
      const save = document.createElement("button");
      save.type = "submit";
      save.className = "button-primary";
      save.textContent = "Lưu và gửi lại";
      save.disabled = true;
      input.addEventListener("input", () => {
        const value = input.value.trim();
        save.disabled = !value || value === content;
      });
      cancel.addEventListener("click", () => {
        bubble.replaceChildren();
        renderMarkdown(bubble, content);
        edit.hidden = false;
        edit.focus();
      });
      form.addEventListener("submit", (event) => {
        event.preventDefault();
        const value = input.value.trim();
        if (canEditMessage() && value && value !== content) onEditMessage(index, value);
      });
      actions.append(cancel, save);
      form.append(input, actions);
      edit.hidden = true;
      bubble.replaceChildren(form);
      input.focus();
    });
    label.append(edit);
  }

  function addMessage(
    role,
    content,
    isError = false,
    systemData = null,
    searchQuery = null,
    searchAction = null,
    searchResults = null,
    searchTimings = null,
    searchCacheHit = null,
    searchCacheCosineScore = null,
    searchCachedQuery = null,
    chatTimings = null,
    searchTotalChunks = null,
    scrapedPageCount = null,
    responseDurationSeconds = null,
    status = null,
    messageIndex = history.length - 1,
  ) {
    emptyState.hidden = true;
    if (role === "assistant" && !isError) content = normalizeAssistantMessage(content);
    const row = document.createElement("article");
    row.className = `message ${role}${isError ? " error" : ""}`;

    const label = document.createElement("div");
    label.className = "message-label";
    label.textContent = role === "user" ? "Bạn" : isError ? "Có lỗi xảy ra" : "Trợ lý";
    if (
      role === "assistant"
      && !isError
      && typeof responseDurationSeconds === "number"
      && Number.isFinite(responseDurationSeconds)
      && responseDurationSeconds >= 0
    ) {
      const responseTimer = document.createElement("span");
      responseTimer.className = "response-timer";
      responseTimer.setAttribute("role", "timer");
      responseTimer.setAttribute("aria-label", "Thời gian phản hồi");
      responseTimer.textContent = `· ${responseDurationSeconds.toLocaleString("vi-VN", {
        minimumFractionDigits: 1,
        maximumFractionDigits: 1,
      })} giây`;
      label.append(responseTimer);
    }

    const bubble = document.createElement("div");
    bubble.className = "bubble";
    if (isError) bubble.textContent = content;
    else {
      renderMarkdown(bubble, content);
      if (role === "assistant") {
        addSystemData(
          bubble,
          systemData,
          searchQuery,
          searchAction,
          searchResults,
          searchTimings,
          searchCacheHit,
          searchCacheCosineScore,
          searchCachedQuery,
          chatTimings,
          searchTotalChunks,
          scrapedPageCount,
          status,
        );
      }
    }
    row.append(label, bubble);
    if (role === "user") addEditButton(label, bubble, content, messageIndex);
    conversation.append(row);
    updateConversationNavigation();
    scrollConversationToBottom();
    return row;
  }

  function renderConversation(messages) {
    const normalizedMessages = messages.map((message) => (
      message.role === "assistant"
        ? { ...message, content: normalizeAssistantMessage(message.content) }
        : message
    ));
    history.splice(0, history.length, ...normalizedMessages);
    conversation.querySelectorAll(".message").forEach((message) => message.remove());
    emptyState.hidden = normalizedMessages.length > 0;
    normalizedMessages.forEach(({
      role,
      content,
      systemData,
      searchQuery,
      searchAction,
      searchResults,
      searchTimings,
      searchCacheHit,
      searchCacheCosineScore,
      searchCachedQuery,
      chatTimings,
      searchTotalChunks,
    scrapedPageCount,
      responseDurationSeconds,
      status,
    }, index) => (
      addMessage(
        role,
        content,
        false,
        systemData,
        searchQuery,
        searchAction,
        searchResults,
        searchTimings,
        searchCacheHit,
        searchCacheCosineScore,
        searchCachedQuery,
        chatTimings,
        searchTotalChunks,
    scrapedPageCount,
        responseDurationSeconds,
        status,
        index,
      )
    ));
    conversation.scrollTo({ top: conversation.scrollHeight, behavior: "auto" });
    updateConversationNavigation();
  }

  function renderAssistantResponse(bubble, content, responseDetails) {
    bubble.replaceChildren();
    renderMarkdown(bubble, content);
    addSystemData(
      bubble,
      responseDetails.systemData,
      responseDetails.searchQuery,
      responseDetails.searchAction,
      responseDetails.searchResults,
      responseDetails.searchTimings,
      responseDetails.searchCacheHit,
      responseDetails.searchCacheCosineScore,
      responseDetails.searchCachedQuery,
      responseDetails.chatTimings,
      responseDetails.searchTotalChunks,
      responseDetails.scrapedPageCount,
      responseDetails.status,
    );
  }

  return {
    addMessage,
    normalizeAssistantMessage,
    renderAssistantResponse,
    renderConversation,
  };
}
