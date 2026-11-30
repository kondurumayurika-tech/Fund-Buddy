"""All custom CSS for the Streamlit UI.

streamlit_app.py injects CSS once with st.markdown(css, unsafe_allow_html=True).
"""

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Nunito:wght@400;600;700;800&display=swap');
@import url('https://fonts.googleapis.com/css2?family=Caveat:wght@700&display=swap');

html, body, [data-testid="stAppViewContainer"] {
  font-family: 'Nunito', sans-serif !important;
  color: #0E2415;
}

/* Page background: pale green with a 22px dot grid. */
[data-testid="stAppViewContainer"] {
  background-color: #E6F2E0;
  background-image: radial-gradient(#C3E2C7 1.5px, transparent 1.5px);
  background-size: 22px 22px;
}

/* Keep the chat column narrow and close to the top. */
[data-testid="stMainBlockContainer"] {
  max-width: 940px;
  padding-top: 26px;
}

/* ---------- Sidebar ---------- */
[data-testid="stSidebar"] {
  background-color: #14301F !important;
  color: #E6F2E0 !important;
}
[data-testid="stSidebar"] * { color: #E6F2E0 !important; }

.ff-side-head {
  display: flex; align-items: center; gap: 10px; margin-bottom: 22px;
}
.ff-side-avatar { width: 48px; height: 48px; flex: 0 0 auto; }
.ff-side-name {
  font-size: 19px; font-weight: 800; line-height: 1.1;
  color: #E6F2E0 !important;
}
.ff-side-tag {
  font-size: 13px; font-weight: 600; margin-top: 3px;
  color: #9FD0A8 !important;
}
.ff-side-label {
  font-size: 12px; font-weight: 800; letter-spacing: .12em;
  margin: 8px 0 10px; color: #9FD0A8 !important;
}

/* The one AMC that has ingested data is selected. */
[data-testid="stSidebar"] button[kind="secondary"] {
  background: #E6F2E0 !important;
  color: #0E2415 !important;
  border: 0 !important;
  border-radius: 16px !important;
  font-family: 'Nunito', sans-serif !important;
  font-size: 15px !important;
  font-weight: 800 !important;
  padding: 12px 16px 12px 42px !important;
  position: relative;
}
[data-testid="stSidebar"] button[kind="secondary"] p,
[data-testid="stSidebar"] button[kind="secondary"] span {
  color: #0E2415 !important;
}
[data-testid="stSidebar"] button[kind="secondary"]::before {
  content: "✓";
  position: absolute; left: 14px; top: 50%;
  transform: translateY(-50%);
  width: 18px; height: 18px; border-radius: 50%;
  background: #00B386; color: #FFFFFF;
  display: flex; align-items: center; justify-content: center;
  font-size: 12px; font-weight: 900;
}

/* Style for any future AMC that has no data: not shown yet. */
.ff-amc-unselected button {
  background: rgba(255, 255, 255, 0.09) !important;
  color: #E6F2E0 !important;
  border-radius: 16px !important;
  font-weight: 700 !important;
  transition: transform .15s, background .15s;
}
.ff-amc-unselected button:hover {
  background: rgba(255, 255, 255, 0.16) !important;
  transform: translateX(4px);
}
.ff-amc-disabled {
  margin-top: 10px; padding: 11px 14px; border-radius: 16px;
  background: rgba(255, 255, 255, 0.09);
  opacity: .55; font-size: 13px; font-weight: 700;
}

.ff-side-card {
  display: flex; gap: 10px; margin-top: 26px; padding: 16px;
  background: rgba(255, 255, 255, 0.09);
  border-radius: 18px;
  font-size: 13px; line-height: 1.45;
  color: #BFE0C5 !important;
}
.ff-side-card svg { flex: 0 0 auto; margin-top: 1px; }
.ff-side-card a {
  color: #9FD0A8 !important; font-weight: 800;
  text-decoration: none;
}
.ff-side-card a:hover { text-decoration: underline; }

/* ---------- Header ---------- */
.ff-header {
  display: flex; align-items: center; justify-content: space-between;
  flex-wrap: wrap; gap: 16px; margin: 0 0 18px;
}
.ff-header h1 {
  margin: 0; font-size: 28px; font-weight: 800; color: #0E2415;
}
.ff-subtitle {
  margin-top: 4px; font-size: 14px; font-weight: 600; color: #3F6B4C;
}
.ff-pill {
  background: #CFF2E5; color: #0B5D46;
  font-weight: 800; font-size: 13px;
  padding: 6px 14px; border-radius: 999px; white-space: nowrap;
}

/* ---------- Bubbles ---------- */
.ff-row {
  display: flex; align-items: flex-end; gap: 10px; margin: 12px 0;
  width: 100%; min-width: 0; box-sizing: border-box;
}
.ff-user-row { justify-content: flex-end; }
.ff-avatar { width: 36px; height: 36px; display: block; flex: 0 0 auto; }
.ff-avatar.bob { animation: sprout-bob 2.4s ease-in-out infinite; }
@keyframes sprout-bob {
  0%, 100% { transform: translateY(0) rotate(-4deg); }
  50% { transform: translateY(-4px) rotate(4deg); }
}

.bubble-bot {
  background: #FFFFFF; color: #0E2415;
  border-radius: 22px 22px 22px 6px;
  padding: 16px 20px; font-size: 16px; line-height: 1.5;
  box-shadow: 0 4px 14px rgba(31, 74, 46, .08);
  transition: transform .15s, box-shadow .15s;
  max-width: 700px;
}
.bubble-bot:hover {
  transform: translateY(-3px) rotate(-.4deg);
  box-shadow: 0 10px 24px rgba(31, 74, 46, .16);
}
.welcome-bubble { max-width: 680px; }
.bubble-user {
  background: #2E6B3F; color: #FFFFFF;
  border-radius: 22px 22px 6px 22px;
  padding: 12px 20px; font-size: 16px; font-weight: 700;
  align-self: flex-end; max-width: 78%;
}
.bubble-refusal {
  background: #FFF6DB; border: 1.5px solid #F0DC9A;
  border-radius: 22px 22px 22px 6px;
  padding: 16px 20px; max-width: 700px;
}
.bubble-notfound {
  background: #EDEFEA; color: #3A3F36;
  border-radius: 22px 22px 22px 6px;
  padding: 16px 20px; max-width: 700px;
}
.bubble-bot, .bubble-user, .bubble-refusal, .bubble-notfound {
  box-sizing: border-box; min-width: 0; overflow-wrap: anywhere;
}

.ff-meta { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
.chip-source {
  background: #D3EDD6; color: #0E2415;
  font-weight: 800; font-size: 13px;
  padding: 7px 12px; border-radius: 999px; text-decoration: none;
}
.chip-date {
  background: #FFF1B8; color: #5A4A00;
  font-weight: 700; font-size: 13px;
  padding: 7px 12px; border-radius: 999px;
}

/* The dashed row that holds "Ask next:" and its mini chips. */
div[data-testid="stHorizontalBlock"]:has(button[kind="tertiary"]) {
  border-top: 1.5px dashed #B7DCBD;
  padding-top: 12px; margin: 12px 0 0 46px;
  gap: 8px; flex-wrap: wrap; align-items: center;
}
.ask-next-label {
  font-size: 13px; color: #3F6B4C; font-weight: 700;
}

/* ---------- Chips, input and buttons in the main column ---------- */
[data-testid="stMainBlockContainer"] button[kind="secondary"] {
  background: #FFFFFF !important;
  color: #1F4A2E !important;
  border: 1.5px solid #A9D1AE !important;
  border-radius: 999px !important;
  font-family: 'Nunito', sans-serif !important;
  font-size: 14px !important; font-weight: 700 !important;
  padding: 10px 16px !important;
  transition: transform .15s, background .15s, border-color .15s;
}
[data-testid="stMainBlockContainer"] button[kind="secondary"]:hover {
  background: #C9E8CC !important;
  border-color: #2E6B3F !important;
  transform: translateY(-3px) rotate(-2deg);
}

[data-testid="stMainBlockContainer"] button[kind="tertiary"] {
  background: #E6F2E0 !important;
  color: #1F4A2E !important;
  border: 0 !important;
  border-radius: 999px !important;
  font-family: 'Nunito', sans-serif !important;
  font-size: 13px !important; font-weight: 700 !important;
  padding: 8px 12px !important; min-height: 36px;
  transition: transform .15s, background .15s;
}
[data-testid="stMainBlockContainer"] button[kind="tertiary"]:hover {
  background: #C9E8CC !important;
  transform: translateY(-3px) rotate(-2deg);
}

[data-testid="stMainBlockContainer"] button[kind="primary"] {
  background: #2E6B3F !important;
  color: #FFFFFF !important;
  border: 0 !important;
  border-radius: 18px !important;
  font-family: 'Nunito', sans-serif !important;
  font-size: 16px !important; font-weight: 800 !important;
  height: 52px; padding: 0 28px !important;
  transition: transform .15s, background .15s;
}
[data-testid="stMainBlockContainer"] button[kind="primary"]:hover {
  background: #0E2415 !important;
  transform: scale(1.04);
}

/* A selected scheme is green, but keeps the small pill shape. */
div[data-testid="stHorizontalBlock"]:has(button[kind="secondary"])
  button[kind="primary"] {
  height: auto !important;
  padding: 10px 16px !important;
  border-radius: 999px !important;
  border: 1.5px solid #2E6B3F !important;
  font-size: 14px !important;
}

/* Empty-state example bubbles: one at a time for ~10s, then it fades away. */
[data-testid="stMainBlockContainer"] .st-key-examples {
  position: relative; height: 52px; margin: 8px 0 6px;
  flex: none !important;
}
[data-testid="stMainBlockContainer"] .st-key-examples button {
  background: #FFFFFF !important;
  border: 1.5px solid #A9D1AE !important;
  color: #1F4A2E !important;
  border-radius: 999px !important;
  font-family: 'Nunito', sans-serif !important;
  font-size: 15px !important; font-weight: 700 !important;
  padding: 12px 20px !important;
  box-shadow: 0 6px 16px rgba(31, 74, 46, .12);
  opacity: 0;
  animation: pop .5s cubic-bezier(.34, 1.56, .64, 1) both,
             floaty 3.2s ease-in-out infinite;
}
[data-testid="stMainBlockContainer"] .st-key-examples button:hover {
  background: #C9E8CC !important;
}
[data-testid="stMainBlockContainer"] .st-key-examples button:focus-visible {
  outline: 2px solid #2E6B3F;
  outline-offset: 3px;
}
@keyframes pop {
  0% { opacity: 0; transform: scale(.4) translateY(14px); }
  100% { opacity: 1; transform: scale(1) translateY(0); }
}
@keyframes floaty {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-6px); }
}
/* Each wrapper owns one 10s slot, then hides until the chat resets. */
[data-testid="stMainBlockContainer"] .st-key-examples .st-key-example1 {
  animation: example-slot 30s linear both;
}
[data-testid="stMainBlockContainer"] .st-key-examples .st-key-example2 {
  animation: example-slot 30s linear 10s both;
}
[data-testid="stMainBlockContainer"] .st-key-examples .st-key-example3 {
  animation: example-slot 30s linear 20s both;
}
@keyframes example-slot {
  0%   { opacity: 0; visibility: hidden; }
  2%   { opacity: 1; visibility: visible; }
  30%  { opacity: 1; visibility: visible; }
  34%  { opacity: 0; visibility: hidden; }
  100% { opacity: 0; visibility: hidden; }
}
/* All three share one spot near the arrow's start, just above Send. */
[data-testid="stMainBlockContainer"] .st-key-examples .st-key-example1,
[data-testid="stMainBlockContainer"] .st-key-examples .st-key-example_row2 {
  position: absolute; right: 86px; bottom: -16px; margin: 0;
  width: max-content !important; max-width: none !important; flex: none !important;
}
[data-testid="stMainBlockContainer"] .st-key-examples .st-key-example2,
[data-testid="stMainBlockContainer"] .st-key-examples .st-key-example3 {
  position: absolute; right: 0; bottom: -16px; margin: 0;
  width: max-content !important; max-width: none !important; flex: none !important;
}
[data-testid="stMainBlockContainer"] .st-key-examples .st-key-example1 button {
  margin-left: 0; animation-delay: .2s, 1s;
}
[data-testid="stMainBlockContainer"] .st-key-examples .st-key-example2 button {
  margin-left: 0; animation-delay: 10.2s, 11s;
}
[data-testid="stMainBlockContainer"] .st-key-examples .st-key-example3 button {
  margin-left: 0; animation-delay: 20.2s, 21s;
}

/* Arrow that points at Send, empty state only. */
.ff-arrow-row {
  display: flex; align-items: flex-end; justify-content: flex-end;
  gap: 8px; height: 62px; padding-right: 6px;
  margin-bottom: -10px; pointer-events: none;
}
.ff-arrow-label {
  font-family: 'Caveat', cursive;
  font-size: 24px; font-weight: 700; color: #3F6B4C;
  line-height: 1; margin-bottom: 28px;
  transform: rotate(-3deg); transform-origin: right center;
  opacity: 0; animation: fade-label .6s ease-out 1.7s forwards;
}
@keyframes fade-label { to { opacity: 1; } }
.ff-arrow-row svg { display: block; }
.arrow-line {
  stroke-dasharray: 140; stroke-dashoffset: 140;
  animation: draw .8s ease-out 1.1s forwards;
}
@keyframes draw { to { stroke-dashoffset: 0; } }

[data-testid="stMainBlockContainer"] [data-testid="stTextInput"] input {
  height: 52px;
  background: #FFFFFF;
  border: 1.5px solid #A9D1AE;
  border-radius: 18px;
  padding: 0 16px;
  font-family: 'Nunito', sans-serif;
  font-size: 15px;
}
[data-testid="stMainBlockContainer"] [data-testid="stTextInput"] input::placeholder {
  color: #3F6B4C;
}

.ff-note {
  text-align: center; font-size: 13px; font-weight: 700;
  color: #3F6B4C; margin-top: 12px;
}

@media (max-width: 640px), (pointer: coarse) {
  [data-testid="stMainBlockContainer"] [data-testid="stElementContainer"]:has(.ff-row) {
    width: 100% !important; max-width: 100% !important; min-width: 0 !important;
  }
  [data-testid="stMainBlockContainer"] {
    width: 100% !important; max-width: 100% !important;
    padding-left: 12px !important; padding-right: 12px !important;
    box-sizing: border-box !important;
  }
  [data-testid="stMainBlockContainer"] .stMarkdown,
  [data-testid="stMainBlockContainer"] .stMarkdownContainer {
    width: 100%; max-width: 100%; min-width: 0; box-sizing: border-box;
  }
  .ff-header h1 { font-size: 24px; }
  .ff-avatar { width: 28px; height: 28px; }
  .ff-row { width: 100%; max-width: 100%; min-width: 0; gap: 8px; }
  .ff-row:not(.ff-user-row) > .bubble-bot,
  .ff-row:not(.ff-user-row) > .bubble-refusal,
  .ff-row:not(.ff-user-row) > .bubble-notfound {
    flex: 1 1 0;
    width: 0;
    max-width: calc(100% - 36px);
  }
  /* Give user rows a viewport-based width; Streamlit can shrink their parent. */
  .ff-row.ff-user-row {
    width: calc(100vw - 32px) !important;
    max-width: calc(100vw - 32px) !important;
    justify-content: flex-end;
  }
  .ff-row.ff-user-row > .bubble-user {
    margin-left: auto;
    margin-right: 0;
    max-width: 88%;
  }
  div[data-testid="stHorizontalBlock"]:has(button[kind="tertiary"]) {
    margin-left: 0;
  }
  .ff-arrow-row { display: none; }
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation: none !important; transition: none !important;
  }
  /* Show every example at once and finish the arrow; no timing or motion. */
  [data-testid="stMainBlockContainer"] .st-key-examples .st-key-example1,
  [data-testid="stMainBlockContainer"] .st-key-examples .st-key-example2,
  [data-testid="stMainBlockContainer"] .st-key-examples .st-key-example3 {
    opacity: 1 !important; visibility: visible !important;
  }
  .st-key-examples button { opacity: 1 !important; }
  .ff-arrow-label { opacity: 1 !important; }
  .arrow-line { stroke-dashoffset: 0 !important; }
}
</style>
"""
