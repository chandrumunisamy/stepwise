const $ = (selector) => document.querySelector(selector);
const labels = {calc: "Calculator", docs: "Documents", multi: "Multi-step", sql: "Database", unanswerable: "Unanswerable"};
const details = $("#details");
const list = $("#tasks");
const category = $("#category");
const suiteButtons = [...document.querySelectorAll("[data-suite]")];
let data;
let suite = "heldout";
let selected;

function element(tag, content, className) {
  const node = document.createElement(tag);
  if (content != null) node.textContent = content;
  if (className) node.className = className;
  return node;
}

function renderRun(title, run) {
  const card = element("article", null, "run");
  const header = element("header");
  header.append(element("span", title), element("span", run.passed ? "PASS" : "FAIL", run.passed ? "result pass" : "result"));
  const body = element("section");
  body.append(element("p", run.answer || "The agent did not give a final answer.", "answer"),
    element("p", run.reason, "reason"),
    element("p", `${run.llm_calls} model calls · ${run.latency_s.toFixed(1)} s`, "metadata"));
  const disclosure = element("details");
  disclosure.append(element("summary", `Tool calls (${run.tool_calls.length})`));
  for (const call of run.tool_calls) {
    const text = [call.tool, JSON.stringify(call.args, null, 2), call.output].filter(Boolean).join("\n");
    disclosure.append(element("pre", text, "call"));
  }
  if (!run.tool_calls.length) disclosure.append(element("p", "No tool calls recorded.", "reason"));
  body.append(disclosure);
  card.append(header, body);
  return card;
}

function renderSelected(task) {
  const grid = element("div", null, "runs");
  grid.append(renderRun("Without guards", task.baseline), renderRun("With guards", task.guards));
  details.replaceChildren(
    element("p", `${task.id} / ${labels[task.category]}`, "kicker"),
    element("h3", task.question, "question"),
    element("p", `Expected: ${task.expected}`, "gold"),
    grid
  );
}

function renderTasks() {
  const available = data[suite].filter((t) => !category.value || t.category === category.value);
  if (!available.some((t) => t.id === selected)) selected = available[0].id;
  list.replaceChildren(...available.map((task) => {
    const button = element("button", null, "task");
    button.type = "button";
    button.setAttribute("aria-current", String(task.id === selected));
    button.append(element("span", task.id), element("small", task.question));
    button.addEventListener("click", () => {
      selected = task.id;
      for (const other of list.children) other.setAttribute("aria-current", String(other === button));
      renderSelected(task);
    });
    return button;
  }));
  list.scrollTop = 0;
  renderSelected(available.find((t) => t.id === selected));
}

function setSuite(value) {
  suite = value;
  selected = undefined;
  for (const button of suiteButtons) button.setAttribute("aria-pressed", String(button.dataset.suite === suite));
  category.replaceChildren(new Option("All categories", ""), ...Object.entries(labels).map(([key, label]) => new Option(label, key)));
  renderTasks();
}

try {
  const response = await fetch("./runs.json");
  if (!response.ok) throw new Error("Saved runs could not be loaded");
  data = await response.json();
  suiteButtons.forEach((button) => button.addEventListener("click", () => setSuite(button.dataset.suite)));
  category.addEventListener("change", renderTasks);
  setSuite("heldout");
} catch (error) {
  details.replaceChildren(element("p", `${error.message}. Reload the page to retry.`));
}
