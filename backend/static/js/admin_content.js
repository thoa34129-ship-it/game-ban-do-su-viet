/* Admin content (§B6.7): tabs Sự kiện / Câu hỏi / Nhập JSON.
 * - Events/questions CRUD via /api/admin/events and /api/admin/questions. Client-side checks mirror the
 *   structural limits (ids, required fields, lengths from the maxlength attributes, mcq = 4 options,
 *   order = 3–5 options, answer shape) for UX only; the content rules (e.g. >= 2 non-web sources) are owned
 *   by the server validator and its issues (422 content_invalid) are listed in the page.
 * - Import: FileReader + JSON.parse ("Tệp JSON không hợp lệ"), dry run first, then apply.
 * Requires api.js. Text is inserted with textContent only. */
(function () {
  "use strict";
  const api = window.BandoApi;
  const chapterSelect = document.getElementById("chapter-select");
  const status = document.getElementById("content-status");
  const issueList = document.getElementById("issue-list");
  if (!chapterSelect) return;

  const ID_RE = /^[a-z0-9_]{3,64}$/;
  const MAX_IMPORT_BYTES = 1024 * 1024;

  // ------------------------------------------------------------------ feedback

  function clearFeedback() {
    api.hideStatus(status);
    api.clear(issueList);
    issueList.hidden = true;
  }

  function showIssues(items) {
    api.clear(issueList);
    for (const item of items) {
      const label = item.level === "warning" ? "Cảnh báo" : "Lỗi";
      issueList.appendChild(
        api.el("li", { className: item.level === "warning" ? "issue-warning" : "issue-error" }, [
          api.el("strong", { text: label + ": " }),
          item.path ? api.el("code", { text: item.path }) : null,
          item.path ? " – " : null,
          item.message,
        ])
      );
    }
    issueList.hidden = items.length === 0;
  }

  function showError(err) {
    api.showStatus(status, err.message || "Có lỗi xảy ra.", "error");
    const details = err.details;
    if (err.code === "content_invalid" && details && Array.isArray(details.issues)) {
      showIssues(details.issues);
    } else if (err.code === "validation_error" && Array.isArray(details)) {
      showIssues(
        details.map(function (d) {
          return { level: "error", path: (d.loc || []).join("/"), message: d.msg };
        })
      );
    } else if (err.code === "event_in_use" && details && Array.isArray(details.question_ids)) {
      showIssues([
        { level: "error", path: "", message: "Các câu hỏi đang tham chiếu: " + details.question_ids.join(", ") },
      ]);
    }
  }

  function showLocalErrors(messages) {
    api.showStatus(status, "Vui lòng sửa các lỗi trong biểu mẫu.", "error");
    showIssues(messages.map(function (m) { return { level: "error", path: "", message: m }; }));
  }

  // ------------------------------------------------------------------ tabs

  const tabs = Array.from(document.querySelectorAll('[role="tab"]'));

  function selectTab(tab) {
    for (const t of tabs) {
      const selected = t === tab;
      t.setAttribute("aria-selected", selected ? "true" : "false");
      t.tabIndex = selected ? 0 : -1;
      document.getElementById(t.getAttribute("aria-controls")).hidden = !selected;
    }
    clearFeedback();
  }

  tabs.forEach(function (tab, i) {
    tab.addEventListener("click", function () { selectTab(tab); });
    tab.addEventListener("keydown", function (ev) {
      let target = null;
      if (ev.key === "ArrowRight") target = tabs[(i + 1) % tabs.length];
      else if (ev.key === "ArrowLeft") target = tabs[(i - 1 + tabs.length) % tabs.length];
      else if (ev.key === "Home") target = tabs[0];
      else if (ev.key === "End") target = tabs[tabs.length - 1];
      if (target) {
        ev.preventDefault();
        selectTab(target);
        target.focus();
      }
    });
  });

  // ------------------------------------------------------------------ form helpers

  function field(form, name) {
    return form.elements[name];
  }

  function textValue(form, name) {
    return field(form, name).value.trim();
  }

  function nullable(form, name) {
    const v = textValue(form, name);
    return v === "" ? null : v;
  }

  function intValue(form, name) {
    const raw = textValue(form, name);
    return /^-?\d+$/.test(raw) ? parseInt(raw, 10) : NaN;
  }

  function labelOf(input) {
    const label = input.id ? document.querySelector('label[for="' + input.id + '"]') : null;
    return label ? label.textContent.trim() : input.name;
  }

  function checkCommon(form) {
    const errors = [];
    for (const input of form.querySelectorAll("input[name], textarea[name]")) {
      if (input.type === "hidden" || input.type === "checkbox") continue;
      const value = input.value.trim();
      const name = labelOf(input);
      if (input.required && value === "") errors.push(name + ": bắt buộc nhập.");
      const max = parseInt(input.getAttribute("maxlength") || "0", 10);
      if (max && value.length > max) errors.push(name + ": tối đa " + max + " ký tự.");
      if (input.type === "number" && value !== "") {
        const n = Number(value);
        const min = input.getAttribute("min");
        const maxN = input.getAttribute("max");
        if (!Number.isInteger(n)) errors.push(name + ": phải là số nguyên.");
        else if ((min !== null && n < Number(min)) || (maxN !== null && n > Number(maxN))) {
          errors.push(name + ": phải trong khoảng " + min + "–" + maxN + ".");
        }
      }
    }
    return errors;
  }

  function checkId(value, label, errors, optional) {
    if (optional && value === null) return;
    if (!ID_RE.test(value || "")) errors.push(label + ": 3–64 ký tự a-z, 0-9, dấu _.");
  }

  function setMode(form, titleNode, mode, title) {
    form.elements.mode.value = mode;
    titleNode.textContent = title;
    form.elements.id.readOnly = mode === "edit";
  }

  // ------------------------------------------------------------------ chapter data

  let events = [];
  let questions = [];

  function fillDatalist(id, values) {
    const list = document.getElementById(id);
    api.clear(list);
    for (const v of values) list.appendChild(api.el("option", { value: v.value, label: v.label }));
  }

  async function loadChapter() {
    const cid = encodeURIComponent(chapterSelect.value);
    try {
      const results = await Promise.all([
        api.get("/api/admin/events?chapter_id=" + cid),
        api.get("/api/admin/questions?chapter_id=" + cid),
        api.get("/api/content/chapters/" + cid),
      ]);
      events = results[0];
      questions = results[1];
      fillDatalist(
        "location-ids",
        results[2].locations.map(function (l) { return { value: l.id, label: l.name }; })
      );
      fillDatalist("event-ids", events.map(function (e) { return { value: e.id, label: e.title }; }));
      renderEvents();
      renderQuestions();
    } catch (err) {
      showError(err);
    }
  }

  function rowButton(text, handler) {
    const b = api.el("button", { type: "button", className: "button button-small", text: text });
    b.addEventListener("click", handler);
    return b;
  }

  async function remove(kind, id) {
    const what = kind === "events" ? "sự kiện" : "câu hỏi";
    if (!window.confirm("Xóa " + what + " “" + id + "”? Thao tác này không thể hoàn tác.")) return;
    clearFeedback();
    try {
      await api.del("/api/admin/" + kind + "/" + encodeURIComponent(id));
      api.showStatus(status, "Đã xóa " + what + " " + id + ".", "success");
      await loadChapter();
    } catch (err) {
      showError(err);
    }
  }

  // ------------------------------------------------------------------ events

  const eventForm = document.getElementById("event-form");
  const eventTitle = document.getElementById("event-form-title");
  const eventRows = document.getElementById("event-rows");

  function renderEvents() {
    api.clear(eventRows);
    for (const ev of events) {
      eventRows.appendChild(
        api.el("tr", null, [
          api.el("td", null, api.el("code", { text: ev.id })),
          api.el("td", { text: ev.date_label }),
          api.el("td", { text: ev.title }),
          api.el("td", { text: ev.in_timeline ? "Có" : "Không" }),
          api.el("td", { className: "actions" }, [
            rowButton("Sửa", function () { editEvent(ev); }),
            rowButton("Xóa", function () { remove("events", ev.id); }),
          ]),
        ])
      );
    }
  }

  function resetEventForm() {
    eventForm.reset();
    setMode(eventForm, eventTitle, "create", "Thêm sự kiện mới");
  }

  function editEvent(ev) {
    clearFeedback();
    setMode(eventForm, eventTitle, "edit", "Sửa sự kiện " + ev.id);
    const f = eventForm.elements;
    f.id.value = ev.id;
    f.revealed_by_location_id.value = ev.revealed_by_location_id || "";
    f.location_id.value = ev.location_id || "";
    f.year.value = String(ev.year);
    f.sort_key.value = String(ev.sort_key);
    f.date_label.value = ev.date_label;
    f.title.value = ev.title;
    f.summary.value = ev.summary;
    f.character_ids.value = ev.character_ids.join(", ");
    f.in_timeline.checked = !!ev.in_timeline;
    f.sources.value = ev.sources.map(function (s) { return s.source_id + " | " + s.locator; }).join("\n");
    f.source_note.value = ev.source_note;
    f.verified.checked = !!ev.verified;
    f.revealed_by_location_id.focus();
  }

  function parseSources(text, errors) {
    const out = [];
    text.split("\n").forEach(function (line, i) {
      const raw = line.trim();
      if (!raw) return;
      const idx = raw.indexOf("|");
      const sid = idx < 0 ? raw : raw.slice(0, idx).trim();
      const locator = idx < 0 ? "" : raw.slice(idx + 1).trim();
      if (!ID_RE.test(sid) || !locator || locator.length > 200) {
        errors.push("Nguồn, dòng " + (i + 1) + ": cần dạng “mã nguồn | vị trí trích dẫn” (vị trí 1–200 ký tự).");
        return;
      }
      out.push({ source_id: sid, locator: locator });
    });
    if (out.length > 10) errors.push("Nguồn: tối đa 10 nguồn.");
    return out;
  }

  function buildEvent(errors) {
    const f = eventForm;
    const body = {
      id: textValue(f, "id"),
      chapter_id: chapterSelect.value,
      revealed_by_location_id: textValue(f, "revealed_by_location_id"),
      location_id: nullable(f, "location_id"),
      year: intValue(f, "year"),
      sort_key: intValue(f, "sort_key"),
      date_label: textValue(f, "date_label"),
      title: textValue(f, "title"),
      summary: textValue(f, "summary"),
      character_ids: textValue(f, "character_ids").split(",").map(function (s) { return s.trim(); }).filter(Boolean),
      in_timeline: field(f, "in_timeline").checked,
      sources: parseSources(field(f, "sources").value, errors),
      source_note: textValue(f, "source_note"),
      verified: field(f, "verified").checked,
    };
    checkId(body.id, "Mã sự kiện", errors);
    checkId(body.revealed_by_location_id, "Địa danh mở khóa", errors);
    checkId(body.location_id, "Nơi diễn ra", errors, true);
    body.character_ids.forEach(function (c) { checkId(c, "Mã nhân vật “" + c + "”", errors); });
    if (body.character_ids.length > 10) errors.push("Mã nhân vật: tối đa 10.");
    if (Number.isInteger(body.year) && Number.isInteger(body.sort_key) && Math.floor(body.sort_key / 100) !== body.year) {
      errors.push("Khóa sắp xếp: nên bằng năm × 100 + thứ tự (ví dụ " + body.year * 100 + ").");
    }
    if (body.verified && !body.source_note) errors.push("Ghi chú đối chiếu: bắt buộc khi đánh dấu đã đối chiếu.");
    return body;
  }

  eventForm.addEventListener("submit", async function (ev) {
    ev.preventDefault();
    clearFeedback();
    const errors = checkCommon(eventForm);
    const body = buildEvent(errors);
    if (errors.length) {
      showLocalErrors(errors);
      return;
    }
    const editing = eventForm.elements.mode.value === "edit";
    try {
      if (editing) await api.put("/api/admin/events/" + encodeURIComponent(body.id), body);
      else await api.post("/api/admin/events", body);
      api.showStatus(status, (editing ? "Đã lưu sự kiện " : "Đã tạo sự kiện ") + body.id + ".", "success");
      resetEventForm();
      await loadChapter();
    } catch (err) {
      showError(err);
    }
  });
  document.getElementById("event-new").addEventListener("click", function () {
    clearFeedback();
    resetEventForm();
    eventForm.elements.id.focus();
  });
  document.getElementById("event-cancel").addEventListener("click", function () {
    clearFeedback();
    resetEventForm();
  });

  // ------------------------------------------------------------------ questions

  const questionForm = document.getElementById("question-form");
  const questionTitle = document.getElementById("question-form-title");
  const questionRows = document.getElementById("question-rows");
  const TYPE_LABELS = { mcq: "Trắc nghiệm", order: "Sắp xếp" };

  function renderQuestions() {
    api.clear(questionRows);
    for (const q of questions) {
      questionRows.appendChild(
        api.el("tr", null, [
          api.el("td", null, api.el("code", { text: q.id })),
          api.el("td", { text: TYPE_LABELS[q.type] || q.type }),
          api.el("td", { text: q.location_id || "–" }),
          api.el("td", { text: q.prompt }),
          api.el("td", { className: "actions" }, [
            rowButton("Sửa", function () { editQuestion(q); }),
            rowButton("Xóa", function () { remove("questions", q.id); }),
          ]),
        ])
      );
    }
  }

  function resetQuestionForm() {
    questionForm.reset();
    setMode(questionForm, questionTitle, "create", "Thêm câu hỏi mới");
  }

  function editQuestion(q) {
    clearFeedback();
    setMode(questionForm, questionTitle, "edit", "Sửa câu hỏi " + q.id);
    const f = questionForm.elements;
    f.id.value = q.id;
    f.type.value = q.type;
    f.location_id.value = q.location_id || "";
    f.event_id.value = q.event_id || "";
    f.prompt.value = q.prompt;
    f.options.value = q.options.join("\n");
    f.answer.value = Array.isArray(q.answer) ? q.answer.join(",") : String(q.answer);
    f.hint.value = q.hint;
    f.explanation.value = q.explanation;
    f.difficulty.value = String(q.difficulty);
    f.position.value = String(q.position);
    f.type.focus();
  }

  function buildQuestion(errors) {
    const f = questionForm;
    const type = field(f, "type").value;
    const options = field(f, "options").value.split("\n").map(function (s) { return s.trim(); }).filter(Boolean);
    const answerRaw = textValue(f, "answer");
    const body = {
      id: textValue(f, "id"),
      chapter_id: chapterSelect.value,
      location_id: nullable(f, "location_id"),
      event_id: nullable(f, "event_id"),
      type: type,
      prompt: textValue(f, "prompt"),
      options: options,
      answer: null,
      hint: textValue(f, "hint"),
      explanation: textValue(f, "explanation"),
      difficulty: intValue(f, "difficulty"),
      position: intValue(f, "position"),
    };
    checkId(body.id, "Mã câu hỏi", errors);
    checkId(body.location_id, "Địa danh", errors, true);
    checkId(body.event_id, "Sự kiện liên quan", errors, true);
    const n = options.length;
    if (type === "mcq" && n !== 4) errors.push("Phương án: câu trắc nghiệm cần đúng 4 phương án (hiện có " + n + ").");
    if (type === "order" && (n < 3 || n > 5)) errors.push("Phương án: câu sắp xếp cần 3–5 phương án (hiện có " + n + ").");
    if (options.some(function (o) { return o.length > 200; })) errors.push("Phương án: mỗi phương án tối đa 200 ký tự.");
    const normalized = options.map(function (o) { return o.normalize("NFC"); });
    if (new Set(normalized).size !== n) errors.push("Phương án: các phương án phải khác nhau.");
    if (type === "mcq") {
      if (/^\d+$/.test(answerRaw) && parseInt(answerRaw, 10) < n) body.answer = parseInt(answerRaw, 10);
      else errors.push("Đáp án: nhập số thứ tự phương án đúng, từ 0 đến " + Math.max(0, n - 1) + ".");
    } else {
      const parts = answerRaw.split(",").map(function (s) { return s.trim(); });
      const nums = parts.map(function (s) { return /^\d+$/.test(s) ? parseInt(s, 10) : -1; });
      const sorted = nums.slice().sort(function (a, b) { return a - b; });
      if (sorted.length === n && sorted.every(function (v, i) { return v === i; })) body.answer = nums;
      else errors.push("Đáp án: cần một hoán vị của 0.." + Math.max(0, n - 1) + ", ví dụ 2,0,1.");
    }
    return body;
  }

  questionForm.addEventListener("submit", async function (ev) {
    ev.preventDefault();
    clearFeedback();
    const errors = checkCommon(questionForm);
    const body = buildQuestion(errors);
    if (errors.length) {
      showLocalErrors(errors);
      return;
    }
    const editing = questionForm.elements.mode.value === "edit";
    try {
      if (editing) await api.put("/api/admin/questions/" + encodeURIComponent(body.id), body);
      else await api.post("/api/admin/questions", body);
      api.showStatus(status, (editing ? "Đã lưu câu hỏi " : "Đã tạo câu hỏi ") + body.id + ".", "success");
      resetQuestionForm();
      await loadChapter();
    } catch (err) {
      showError(err);
    }
  });
  document.getElementById("question-new").addEventListener("click", function () {
    clearFeedback();
    resetQuestionForm();
    questionForm.elements.id.focus();
  });
  document.getElementById("question-cancel").addEventListener("click", function () {
    clearFeedback();
    resetQuestionForm();
  });

  // ------------------------------------------------------------------ import

  const importForm = document.getElementById("import-form");
  const importFile = document.getElementById("import-file");
  const applyButton = document.getElementById("import-apply");
  const importResult = document.getElementById("import-result");
  const importCounts = document.getElementById("import-counts");
  const KIND_LABELS = {
    chapters: "Chương",
    locations: "Địa danh",
    events: "Sự kiện",
    questions: "Câu hỏi",
    sources: "Nguồn",
    characters: "Nhân vật",
  };
  let pendingDoc = null;

  function readFile(file) {
    return new Promise(function (resolve, reject) {
      const reader = new FileReader();
      reader.onload = function () { resolve(String(reader.result)); };
      reader.onerror = function () { reject(reader.error); };
      reader.readAsText(file, "utf-8");
    });
  }

  function renderResult(result) {
    api.clear(importCounts);
    for (const kind of Object.keys(KIND_LABELS)) {
      const deleted = result.deleted && kind in result.deleted ? result.deleted[kind] : "–";
      importCounts.appendChild(
        api.el("tr", null, [
          api.el("th", { scope: "row", text: KIND_LABELS[kind] }),
          api.el("td", { text: result.created[kind] }),
          api.el("td", { text: result.updated[kind] }),
          api.el("td", { text: deleted }),
        ])
      );
    }
    importResult.hidden = false;
    showIssues(result.issues || []);
  }

  async function sendImport(dryRun) {
    const result = await api.post("/api/admin/import?dry_run=" + (dryRun ? "true" : "false"), pendingDoc);
    renderResult(result);
    return result;
  }

  importFile.addEventListener("change", function () {
    pendingDoc = null;
    applyButton.disabled = true;
    importResult.hidden = true;
  });

  importForm.addEventListener("submit", async function (ev) {
    ev.preventDefault();
    clearFeedback();
    pendingDoc = null;
    applyButton.disabled = true;
    importResult.hidden = true;
    const file = importFile.files && importFile.files[0];
    if (!file) {
      showLocalErrors(["Vui lòng chọn một tệp JSON."]);
      return;
    }
    if (file.size > MAX_IMPORT_BYTES) {
      showLocalErrors(["Tệp quá lớn (tối đa 1 MB)."]);
      return;
    }
    let doc;
    try {
      doc = JSON.parse(await readFile(file));
    } catch (e) {
      api.showStatus(status, "Tệp JSON không hợp lệ", "error");
      return;
    }
    if (!doc || typeof doc !== "object" || Array.isArray(doc)) {
      api.showStatus(status, "Tệp JSON không hợp lệ", "error");
      return;
    }
    pendingDoc = doc;
    try {
      const result = await sendImport(true);
      api.showStatus(status, "Chạy thử thành công cho chương " + result.chapter_id + ". Chưa có gì được ghi.", "success");
      applyButton.disabled = false;
    } catch (err) {
      showError(err);
    }
  });

  applyButton.addEventListener("click", async function () {
    if (!pendingDoc) return;
    const cid = pendingDoc.chapter && pendingDoc.chapter.id ? String(pendingDoc.chapter.id) : "";
    const question =
      "Áp dụng tệp nhập cho chương “" + cid + "”? Các địa danh, sự kiện và câu hỏi của chương này không có trong tệp sẽ bị xóa.";
    if (!window.confirm(question)) return;
    clearFeedback();
    applyButton.disabled = true;
    try {
      const result = await sendImport(false);
      api.showStatus(status, "Đã nhập chương " + result.chapter_id + ".", "success");
      pendingDoc = null;
      await loadChapter();
    } catch (err) {
      showError(err);
      applyButton.disabled = false;
    }
  });

  chapterSelect.addEventListener("change", function () {
    clearFeedback();
    resetEventForm();
    resetQuestionForm();
    loadChapter();
  });
  loadChapter();
})();
