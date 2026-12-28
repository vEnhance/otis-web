document.addEventListener("change", (event) => {
  const input = event.target;
  if (!input.matches("input[type=file][data-max-bytes]")) return;

  const tooLarge = [...input.files].some(
    (file) => file.size > Number(input.dataset.maxBytes),
  );
  input.setCustomValidity(tooLarge ? input.dataset.tooLargeMessage : "");
  input.reportValidity();
});
