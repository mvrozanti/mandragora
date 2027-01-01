globalThis.copyInto = async (button, text) => {
  const label = button.dataset.label || (button.dataset.label = button.textContent);
  try {
    await navigator.clipboard.writeText(text);
    button.textContent = "Copied";
  } catch {
    button.textContent = "Blocked by the browser";
  }
  clearTimeout(button.reset);
  button.reset = setTimeout(() => (button.textContent = label), 2000);
};

for (const button of document.querySelectorAll("[data-copy]")) {
  button.onclick = () => copyInto(button, document.getElementById(button.dataset.copy).textContent);
}
