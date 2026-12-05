(() => {
  "use strict";

  const config = window.GAIA_CONFIG || {};
  const apiBase = String(config.apiBaseUrl || "").replace(/\/+$/, "");
  const turnstileSiteKey = String(config.turnstileSiteKey || "").trim();
  const expectedUsername = String(config.username || "").trim();

  const elements = {
    username: document.querySelector("#username"),
    load: document.querySelector("#load-button"),
    run: document.querySelector("#run-button"),
    submit: document.querySelector("#submit-button"),
    download: document.querySelector("#download-button"),
    status: document.querySelector("#status"),
    questions: document.querySelector("#questions-list"),
    questionCount: document.querySelector("#question-count"),
    answers: document.querySelector("#answers-list"),
    answerCount: document.querySelector("#answer-count"),
    warnings: document.querySelector("#warnings"),
    captcha: document.querySelector("#turnstile-container"),
    progressWrap: document.querySelector("#progress-wrap"),
    progressBar: document.querySelector("#progress-bar"),
    progressLabel: document.querySelector("#progress-label"),
    progressCount: document.querySelector("#progress-count"),
    scorePanel: document.querySelector("#score-panel"),
    scoreTitle: document.querySelector("#score-title"),
    scoreMessage: document.querySelector("#score-message"),
    scoreValue: document.querySelector("#score-value"),
  };

  let questions = [];
  let answers = [];
  let captchaWidgetId = null;
  let captchaToken = "";
  let operationInProgress = false;
  let backendReady = false;
  let activeRunReader = null;

  if (expectedUsername) elements.username.value = expectedUsername;

  function setStatus(message, kind = "") {
    elements.status.textContent = message;
    elements.status.dataset.kind = kind;
  }

  function setBusy(busy) {
    operationInProgress = busy;
    elements.load.disabled = busy || !apiBase || !backendReady;
    updateActionButtons();
    elements.download.disabled = busy || !answers.length;
  }

  function updateActionButtons() {
    elements.run.disabled =
      operationInProgress ||
      !apiBase ||
      !backendReady ||
      !questions.length ||
      !captchaToken;
    elements.submit.disabled =
      operationInProgress || !canSubmitAnswers() || !captchaToken;
  }

  function canSubmitAnswers() {
    return Boolean(
      apiBase &&
      backendReady &&
      answers.length &&
      answers.every((answer) => answer.submitted_answer.trim()),
    );
  }

  function takeCaptchaToken() {
    if (!captchaToken) throw new Error("Terminez d’abord la vérification anti-abus.");
    const token = captchaToken;
    captchaToken = "";
    updateActionButtons();
    if (window.turnstile && captchaWidgetId !== null) {
      window.turnstile.reset(captchaWidgetId);
    }
    return token;
  }

  async function apiFetch(path, options = {}) {
    let response;
    try {
      response = await fetch(`${apiBase}${path}`, {
        ...options,
        headers: {
          ...(options.body ? { "Content-Type": "application/json" } : {}),
          ...(options.headers || {}),
        },
      });
    } catch (error) {
      throw new Error("Backend inaccessible. Vérifiez son URL, le CORS et sa disponibilité.");
    }
    if (!response.ok) {
      let detail = `Erreur HTTP ${response.status}`;
      try {
        const body = await response.json();
        if (typeof body.detail === "string") detail = body.detail;
      } catch {
        // Keep the HTTP status when the server does not return JSON.
      }
      throw new Error(detail);
    }
    return response;
  }

  function renderQuestions(items) {
    elements.questions.replaceChildren();
    elements.questionCount.textContent = String(items.length);
    if (!items.length) {
      elements.questions.className = "questions-list empty-state";
      elements.questions.textContent = "Aucune question disponible.";
      return;
    }
    elements.questions.className = "questions-list";
    for (const [index, item] of items.entries()) {
      const article = document.createElement("article");
      article.className = "question-item";
      const meta = document.createElement("div");
      meta.className = "item-meta";
      const number = document.createElement("span");
      number.textContent = `QUESTION ${String(index + 1).padStart(2, "0")}`;
      const level = document.createElement("span");
      level.textContent = item.Level ? `LEVEL ${item.Level}` : "";
      const text = document.createElement("p");
      text.className = "item-text";
      text.textContent = item.question;
      meta.append(number, level);
      article.append(meta, text);
      elements.questions.append(article);
    }
  }

  function renderAnswers(items) {
    elements.answers.replaceChildren();
    elements.answerCount.textContent = String(items.length);
    if (!items.length) {
      elements.answers.className = "answers-list empty-state";
      elements.answers.textContent = "L’agent n’a pas encore généré de réponse.";
      elements.submit.disabled = true;
      elements.download.disabled = true;
      return;
    }
    elements.answers.className = "answers-list";
    for (const [index, item] of items.entries()) {
      const article = document.createElement("article");
      article.className = "answer-item";
      const meta = document.createElement("div");
      meta.className = "item-meta";
      const number = document.createElement("span");
      number.textContent = `RÉPONSE ${String(index + 1).padStart(2, "0")}`;
      const id = document.createElement("span");
      id.textContent = item.task_id;
      const textarea = document.createElement("textarea");
      textarea.setAttribute("aria-label", `Réponse à la question ${index + 1}`);
      textarea.maxLength = 2000;
      textarea.value = item.submitted_answer || "";
      textarea.addEventListener("input", () => {
        answers[index].submitted_answer = textarea.value;
        updateActionButtons();
      });
      meta.append(number, id);
      article.append(meta, textarea);
      elements.answers.append(article);
    }
    updateActionButtons();
    elements.download.disabled = operationInProgress;
  }

  function renderWarnings(items) {
    elements.warnings.replaceChildren();
    elements.warnings.hidden = !items.length;
    for (const warning of items) {
      const p = document.createElement("p");
      p.textContent = `${warning.task_id}: ${warning.message}`;
      elements.warnings.append(p);
    }
  }

  function downloadAnswers() {
    if (!answers.length) return;
    const blob = new Blob([JSON.stringify(answers, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "answers.json";
    link.click();
    URL.revokeObjectURL(url);
  }

  async function loadQuestions() {
    if (!apiBase) {
      setStatus("Configurez apiBaseUrl dans config.js.", "error");
      return;
    }
    setBusy(true);
    setStatus("Récupération des questions officielles…");
    try {
      const response = await apiFetch("/api/questions");
      const result = await response.json();
      if (!Array.isArray(result)) throw new Error("Format inattendu pour les questions.");
      questions = result;
      renderQuestions(questions);
      setStatus(`${questions.length} questions récupérées depuis l’API officielle GAIA.`, "success");
    } catch (error) {
      setStatus(error.message, "error");
    } finally {
      setBusy(false);
    }
  }

  function parseSseEvents(buffer) {
    const parts = buffer.split(/\r?\n\r?\n/);
    const remaining = parts.pop() || "";
    const events = [];
    for (const part of parts) {
      const dataLines = part
        .split(/\r?\n/)
        .filter((line) => line.startsWith("data:"));
      if (!dataLines.length) continue;
      try {
        events.push(JSON.parse(dataLines.map((line) => line.slice(5).trim()).join("\n")));
      } catch {
        throw new Error("Le backend a renvoyé un événement illisible.");
      }
    }
    return { events, remaining };
  }

  async function runAgent() {
    const username = elements.username.value.trim();
    if (!username) {
      setStatus("Saisissez votre nom d’utilisateur Hugging Face.", "error");
      return;
    }
    if (!questions.length) {
      setStatus("Récupérez d’abord les questions GAIA.", "error");
      return;
    }
    setBusy(true);
    answers = [];
    renderAnswers([]);
    renderWarnings([]);
    elements.scorePanel.hidden = true;
    elements.progressWrap.hidden = false;
    elements.progressBar.style.width = "0%";
    elements.progressLabel.textContent = "Démarrage de l’agent…";
    setStatus("L’agent traite les questions. Gardez cette page ouverte.");

    try {
      const turnstileToken = takeCaptchaToken();
      const response = await apiFetch("/api/run", {
        method: "POST",
        body: JSON.stringify({ username, turnstile_token: turnstileToken }),
      });
      if (!response.headers.get("content-type")?.startsWith("text/event-stream")) {
        throw new Error("Le backend n’a pas renvoyé le flux de progression attendu.");
      }
      if (!response.body) throw new Error("Le navigateur ne permet pas de lire la progression du backend.");
      const reader = response.body.getReader();
      activeRunReader = reader;
      const decoder = new TextDecoder();
      let buffer = "";
      let completed = false;

      const handleEvent = (event) => {
        if (event.type === "started") {
          elements.progressCount.textContent = `0 / ${event.total}`;
        } else if (event.type === "progress") {
          const count = Number(event.completed) || 0;
          const total = Number(event.total) || questions.length;
          elements.progressBar.style.width = `${Math.min(100, (count / total) * 100)}%`;
          elements.progressCount.textContent = `${count} / ${total}`;
          elements.progressLabel.textContent = `Question ${count} traitée`;
          answers = questions.slice(0, count).map((question) => ({
            task_id: String(question.task_id),
            submitted_answer: "",
          }));
          const answerIndex = answers.findIndex((answer) => answer.task_id === event.task_id);
          if (answerIndex >= 0) answers[answerIndex].submitted_answer = event.answer || "";
          renderAnswers(answers);
        } else if (event.type === "complete") {
          answers = event.answers || [];
          renderAnswers(answers);
          renderWarnings([
            ...(event.warnings || []),
            ...(event.errors || []).map((item) => ({
              task_id: item.task_id,
              message: `Erreur de génération (${item.error}).`,
            })),
          ]);
          completed = true;
          elements.progressBar.style.width = "100%";
          elements.progressLabel.textContent = "Traitement terminé";
          setStatus(
            event.errors?.length
              ? `Traitement terminé avec ${event.errors.length} erreur(s). Vérifiez les réponses avant soumission.`
              : "Toutes les questions ont été traitées. Vérifiez les réponses avant soumission.",
            event.errors?.length ? "error" : "success",
          );
        } else if (event.type === "error") {
          throw new Error(event.message || "Le traitement a échoué.");
        }
      };

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parsed = parseSseEvents(buffer);
        buffer = parsed.remaining;
        for (const event of parsed.events) handleEvent(event);
      }
      buffer += decoder.decode();
      if (buffer.trim()) {
        const finalEvents = parseSseEvents(`${buffer}\n\n`).events;
        for (const event of finalEvents) handleEvent(event);
      }
      if (!completed) throw new Error("Le backend a interrompu le traitement avant son terme.");
    } catch (error) {
      if (activeRunReader) {
        await activeRunReader.cancel().catch(() => {});
        activeRunReader = null;
      }
      setStatus(error.message, "error");
    } finally {
      activeRunReader = null;
      setBusy(false);
    }
  }

  async function submitAnswers() {
    const username = elements.username.value.trim();
    if (!username || !answers.length) {
      setStatus("Saisissez votre nom et générez d’abord les réponses.", "error");
      return;
    }

    if (!window.confirm("Envoyer ces réponses à l’évaluateur officiel GAIA et mettre à jour le classement ?")) return;
    setBusy(true);
    elements.scorePanel.hidden = true;
    setStatus("Soumission à l’évaluateur officiel…");
    try {
      const turnstileToken = takeCaptchaToken();
      const response = await apiFetch("/api/submit", {
        method: "POST",
        body: JSON.stringify({
          username,
          turnstile_token: turnstileToken,
          answers: answers.map((answer) => ({
            task_id: answer.task_id,
            submitted_answer: answer.submitted_answer.trim(),
          })),
        }),
      });
      const result = await response.json();
      elements.scoreTitle.textContent = result.message || "Soumission traitée";
      elements.scoreMessage.textContent = `${result.correct_count ?? "—"} bonne(s) réponse(s) sur ${result.total_attempted ?? "—"} tentée(s).`;
      elements.scoreValue.textContent =
        typeof result.score === "number" ? `${result.score}%` : "—";
      elements.scorePanel.hidden = false;
      setStatus("Résultat reçu de l’évaluateur officiel GAIA.", "success");
    } catch (error) {
      setStatus(error.message, "error");
    } finally {
      setBusy(false);
    }
  }

  elements.load.addEventListener("click", loadQuestions);
  elements.run.addEventListener("click", runAgent);
  elements.submit.addEventListener("click", submitAnswers);
  elements.download.addEventListener("click", downloadAnswers);

  async function checkBackend() {
    if (!apiBase) {
      setStatus("Configurez apiBaseUrl dans config.js.", "error");
      setBusy(false);
      return;
    }

    setBusy(true);
    setStatus("Vérification de la connexion au backend…");
    try {
      const response = await apiFetch("/api/health");
      const result = await response.json();
      if (result.status !== "ok") {
        throw new Error("Le backend a renvoyé un état inattendu.");
      }
      backendReady = true;
      setStatus(
        !turnstileSiteKey
          ? "Backend connecté. La clé publique Turnstile manque dans config.js : lancement et soumission indisponibles."
          : captchaWidgetId === null
            ? "Backend connecté, mais le widget Turnstile n’est pas disponible. Vérifiez le script Cloudflare et la configuration du domaine."
            : "Backend connecté. Récupérez les questions GAIA pour commencer.",
        turnstileSiteKey && captchaWidgetId !== null ? "success" : "error",
      );
    } catch (error) {
      backendReady = false;
      setStatus(error.message, "error");
    } finally {
      setBusy(false);
    }
  }

  if (expectedUsername) elements.username.readOnly = true;

  function renderCaptcha() {
    if (!turnstileSiteKey || captchaWidgetId !== null) return;
    if (!window.turnstile) {
      setStatus("Le script Cloudflare Turnstile n’a pas pu être chargé.", "error");
      return;
    }

    try {
      captchaWidgetId = window.turnstile.render(elements.captcha, {
        sitekey: turnstileSiteKey,
        "refresh-expired": "auto",
        callback(token) {
          captchaToken = typeof token === "string" ? token : "";
          updateActionButtons();
        },
        "expired-callback"() {
          captchaToken = "";
          updateActionButtons();
        },
        "timeout-callback"() {
          captchaToken = "";
          updateActionButtons();
        },
        "error-callback"() {
          captchaToken = "";
          updateActionButtons();
          setStatus("La vérification anti-abus a échoué. Rechargez le widget et réessayez.", "error");
        },
        "unsupported-callback"() {
          captchaToken = "";
          updateActionButtons();
          setStatus("Ce navigateur ne prend pas en charge la vérification Turnstile.", "error");
        },
      });
    } catch (error) {
      console.error("Could not render the Turnstile widget.", error);
      setStatus("Impossible d’afficher Turnstile. Vérifiez la Site Key publique et le hostname configuré dans Cloudflare.", "error");
    }
  }

  renderCaptcha();
  checkBackend();
})();
