const transcript = document.getElementById("transcript");
const form = document.getElementById("composer");
const input = document.getElementById("question");
const send = document.getElementById("send");
const sendLabel = document.getElementById("send-label");
const coverageText = document.getElementById("coverage-text");
const AMC_URL = "https://groww.in/mutual-funds/amc/hdfc-mutual-funds";

function make(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function scrollToBottom() {
  transcript.scrollTop = transcript.scrollHeight;
}

function setPending(pending) {
  send.disabled = pending;
  input.disabled = pending;
  sendLabel.textContent = pending ? "…" : "Send";
}

function hideWelcome() {
  const welcome = document.getElementById("welcome");
  if (welcome) welcome.remove();
}

function addUserQuestion(question) {
  hideWelcome();
  transcript.appendChild(make("div", "bubble", question));
  scrollToBottom();
}

function addTypingCard() {
  const card = make("article", "card answer-card");
  const dots = make("div", "typing");
  for (let index = 0; index < 3; index += 1) dots.appendChild(make("span"));
  card.appendChild(dots);
  transcript.appendChild(card);
  scrollToBottom();
  return card;
}

function sourceLabel(url, heading) {
  let domain = "approved source";
  try {
    domain = new URL(url).hostname.replace(/^www\./, "");
  } catch (_) {
    // Keep the fallback label when the URL is unusual.
  }
  return heading ? `${domain} · ${heading}` : domain;
}

function renderAnswer(card, data) {
  card.replaceChildren();
  card.className = data.refused ? "card refusal" : "card answer-card";

  if (data.refused) {
    card.appendChild(make("span", "refusal-label", "Not answered"));
    card.appendChild(
      make("p", "answer-text", data.answer || "I can't answer that from the approved sources.")
    );
    const link = make("a", "text-link", "View the approved AMC page ↗");
    link.href = AMC_URL;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    card.appendChild(link);
  } else {
    card.appendChild(make("p", "answer-text", data.answer || ""));
    const meta = make("div", "answer-meta");
    const pill = make("a", "source-pill", sourceLabel(data.citation_url, data.source_heading));
    pill.href = data.citation_url || AMC_URL;
    pill.target = "_blank";
    pill.rel = "noopener noreferrer";
    meta.appendChild(pill);
    if (data.last_updated) meta.appendChild(make("span", "timestamp", data.last_updated));
    card.appendChild(meta);
  }
  scrollToBottom();
}

function renderError(card, message, question) {
  card.replaceChildren();
  card.className = "card error-card";
  card.appendChild(make("p", "answer-text", message || "Something went wrong. Please retry."));
  const retry = make("button", "retry", "Retry");
  retry.type = "button";
  retry.addEventListener("click", () => sendQuestion(question));
  card.appendChild(retry);
  scrollToBottom();
}

async function sendQuestion(question) {
  const text = (question || "").trim();
  if (!text || send.disabled) return;

  addUserQuestion(text);
  const card = addTypingCard();
  setPending(true);

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: text }),
    });

    if (!response.ok) {
      let detail = `Request failed (${response.status}).`;
      try {
        const body = await response.json();
        if (body.detail) detail = body.detail;
      } catch (_) {
        // Keep the status-based message.
      }
      throw new Error(detail);
    }

    renderAnswer(card, await response.json());
  } catch (error) {
    renderError(card, error.message, text);
  } finally {
    setPending(false);
    input.value = "";
    input.focus();
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  sendQuestion(input.value);
});

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => sendQuestion(chip.dataset.question));
});

async function loadCorpus() {
  try {
    const response = await fetch("/api/corpus");
    if (!response.ok) return;
    const data = await response.json();
    const schemes = (data.pages || []).map((page) => page.scheme);
    if (schemes.length) coverageText.textContent = `${schemes.join(", ")}.`;
  } catch (_) {
    // Keep the static coverage text when the API is unavailable.
  }
}

loadCorpus();
