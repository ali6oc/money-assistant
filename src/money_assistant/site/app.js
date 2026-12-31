// Nothing is calculated here. The page sends the numbers off and shows what comes back.

const $ = (id) => document.getElementById(id);
const numbers = $("numbers");
const WEEKLY = ["groceries", "travel", "going_out", "shopping"];
const VERDICTS = { yes: "Looks fine", tight: "Tight", no: "Likely to go overdrawn" };
const IDEAS = [
  "Can I afford an £80 coat?",
  "What bills have I got coming up?",
  "How much did I spend going out last month?",
];
let asking = "nobody"; // who can ask questions: "everyone", "examples" or "nobody"
let latest = 0;

async function send(path, body) {
  const reply = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(45_000),
  }).catch((error) => {
    const slow = error.name === "TimeoutError";
    throw new Error(
      slow
        ? "That's taking too long, so try again in a minute."
        : "Couldn't reach the site. Check your connection and try again.",
    );
  });
  const answer = await reply.json().catch(() => ({}));
  if (!reply.ok) throw new Error(answer.problem || "That didn't work. Check the boxes and try again.");
  return answer;
}

// Runs one of the forms, or a quick look ahead, and puts the answer on the sheet.
async function answer(title, path, body, form) {
  const turn = ++latest;
  const problem = form?.querySelector(".problem");
  const button = form?.querySelector("button:not([type])");
  document.querySelectorAll(".problem").forEach((p) => (p.textContent = ""));
  $("sheet").classList.add("busy");
  const label = button?.textContent;
  if (button) Object.assign(button, { disabled: true, textContent: "Working it out..." });
  try {
    const result = await send(path, body());
    // Someone may have clicked something else while this was on its way.
    if (turn === latest) show(title, result, Boolean(form));
  } catch (error) {
    if (turn === latest) (problem || $("headline")).textContent = error.message;
  } finally {
    if (button) Object.assign(button, { disabled: false, textContent: label });
    if (turn === latest) $("sheet").classList.remove("busy");
  }
}

function show(title, result, scroll) {
  $("asked").textContent = title;
  // A question back has no headline, so the AI's own words go there instead.
  $("headline").textContent = result.headline || result.explanation;
  $("words").replaceChildren(...withPhoneLinks((result.headline && result.explanation) || ""));
  $("byline").hidden = !result.by_ai;
  $("working-title").hidden = !result.working.length;
  $("working").replaceChildren(...result.working.map(line));
  $("range").hidden = !result.range;
  if (result.range) draw(result.range);
  if (scroll && matchMedia("(max-width: 899px)").matches) $("sheet").scrollIntoView();
}

function withPhoneLinks(text) {
  return text.split(/(0800 \d{3} \d{4}|116 123)/).map((part, n) => {
    if (n % 2 === 0) return part;
    return Object.assign(tag("a", part), { href: `tel:${part.replaceAll(" ", "")}` });
  });
}

function line(text) {
  const row = document.createElement("div");
  const split = text.lastIndexOf(": ");
  const [value, reason] = split < 0 ? [""] : text.slice(split + 2).split(/, (?=going by)/);
  row.append(tag("dt", split < 0 ? text : text.slice(0, split)), tag("dd", value));
  if (reason) row.append(tag("small", reason));
  return row;
}

function tag(name, text) {
  const element = document.createElement(name);
  element.textContent = text;
  return element;
}

function draw(range) {
  const from = Math.min(0, range.low_pence);
  const to = Math.max(0, range.high_pence);
  const at = (pence) => ((pence - from) / (to - from || 1)) * 100;
  const [over, left, zero, likely] = $("track").children;
  place(over, at(range.low_pence), at(Math.min(0, range.high_pence)));
  place(left, at(Math.max(0, range.low_pence)), at(range.high_pence));
  over.classList.toggle("alone", range.high_pence <= 0);
  left.classList.toggle("alone", range.low_pence >= 0);
  zero.style.left = `${at(0)}%`;
  zero.className = `zero ${at(0) < 5 ? "at-start" : at(0) > 95 ? "at-end" : ""}`;
  likely.style.left = `${at(range.likely_pence)}%`;
  $("track").parentElement.style.setProperty("--red", `${range.low_pence < 0 ? at(0) : 0}%`);
  for (const end of ["low", "likely", "high"]) $(end).textContent = range[end];
  $("verdict").textContent = VERDICTS[range.verdict];
  $("verdict").dataset.is = range.verdict;
  $("track").ariaLabel = `Probably between ${range.low} and ${range.high}, most likely ${range.likely}`;
}

function place(bar, start, end) {
  bar.style.left = `${start}%`;
  bar.style.width = `${Math.max(0, end - start)}%`;
}

const chosen = () => document.querySelector("[name=who]:checked")?.value;

function who() {
  if (chosen() !== "me") return { example: chosen() };
  // A bill left blank is skipped, but half a bill needs finishing.
  for (const bill of $("bills").children) {
    const [, amount, day] = bill.querySelectorAll("input");
    amount.required = day.required = Boolean(amount.value || day.value);
  }
  if (!numbers.reportValidity()) throw new Error("Fill in your numbers first.");
  const mine = typedIn();
  return { typed_in: { ...mine, bills: mine.bills.filter((bill) => bill.amount) } };
}

function typedIn() {
  const field = (name) => numbers.elements[name];
  const spending = WEEKLY.map((name) => [name, field(name).value.trim() || "0"]);
  return {
    balance: field("balance").value,
    overdrawn: field("overdrawn").checked,
    payday: field("payday").value,
    weekly_spend: Object.fromEntries(spending),
    bills: [...$("bills").children].map((bill) => {
      const [name, amount, day] = [...bill.querySelectorAll("input")].map((box) => box.value);
      return { name: name || "Bill", amount, day: Number(day) };
    }),
  };
}

function addBill(bill = {}) {
  const row = $("bill").content.cloneNode(true).firstElementChild;
  const [name, amount, day] = row.querySelectorAll("input");
  [name.value, amount.value, day.value] = [bill.name || "", bill.amount || "", bill.day || ""];
  row.querySelector("button").onclick = () => {
    row.remove();
    remember();
  };
  $("bills").append(row);
  return name;
}

// Kept for this tab only, so a refresh doesn't lose it. Closing the tab clears it.
function remember() {
  sessionStorage.setItem("numbers", JSON.stringify(typedIn()));
}

function fillIn() {
  const saved = JSON.parse(sessionStorage.getItem("numbers") || "null");
  if (!saved) return ["Rent", "Phone"].forEach((name) => addBill({ name }));
  numbers.elements.balance.value = saved.balance;
  numbers.elements.overdrawn.checked = saved.overdrawn;
  numbers.elements.payday.value = saved.payday;
  for (const [name, amount] of Object.entries(saved.weekly_spend)) {
    numbers.elements[name].value = amount === "0" ? "" : amount;
  }
  saved.bills.forEach(addBill);
}

function choose() {
  const mine = chosen() === "me";
  numbers.hidden = !mine;
  $("example-day").hidden = mine;
  $("question").hidden = !(asking === "everyone" || (asking === "examples" && !mine));
  $("no-questions").hidden = !$("question").hidden;
  if (!mine) return answer("Until payday", "/api/look-ahead", who);
  latest++; // forget any answer still on its way for an example
  $("sheet").classList.remove("busy");
  show("", { headline: "Fill in your numbers to see how you're looking.", working: [] });
}

async function start() {
  const setup = await fetch("/api/setup").then((reply) => reply.json());
  asking = setup.asking;
  $("example-day").textContent = `The examples are made up. For them, today is ${setup.example_day}.`;
  $("who-sees-it").textContent =
    `Your question and the figures needed to answer it go to ${setup.company}'s AI.`;
  $("no-questions").textContent =
    asking === "examples"
      ? "Asking in your own words only works with the examples for now. Checking a price works for everyone."
      : "Asking in your own words is switched off for now.";
  $("examples").append(
    ...setup.examples.map(({ id, name, about }) => {
      const label = tag("label", "");
      label.className = "choice";
      const radio = Object.assign(document.createElement("input"), { type: "radio", name: "who", value: id });
      const text = tag("span", ` ${about}`);
      text.prepend(tag("b", name));
      label.append(radio, text);
      return label;
    }),
  );
  $("ideas").append(
    ...IDEAS.map((idea) => {
      const button = Object.assign(tag("button", idea), { type: "button", className: "quiet" });
      button.onclick = () => {
        $("question").elements.question.value = idea;
        $("question").requestSubmit();
      };
      return button;
    }),
  );
  fillIn();
  $("people").onchange = choose;
  $("examples").querySelector("input").checked = true;
  choose();
}

function onSubmit(form, run) {
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    run();
  });
}

onSubmit(numbers, () => answer("Until payday", "/api/look-ahead", who, numbers));

onSubmit($("price"), () => {
  const { price, name } = $("price").elements;
  const title = `${name.value.trim() || "Something"} for £${price.value.replace("£", "")}`;
  const body = () => ({ who: who(), price: price.value, name: name.value });
  answer(title, "/api/check-price", body, $("price"));
});

onSubmit($("question"), () => {
  const question = $("question").elements.question.value;
  answer(question, "/api/ask", () => ({ who: who(), question }), $("question"));
});

numbers.addEventListener("input", remember);
$("add-bill").onclick = () => addBill().focus();
$("clear").onclick = () => {
  sessionStorage.removeItem("numbers");
  numbers.reset();
  $("bills").replaceChildren();
  fillIn();
  choose();
};

start().catch(() => ($("headline").textContent = "The site didn't load properly. Try refreshing."));
