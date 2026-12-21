const form = document.querySelector("#login-form");
const username = document.querySelector("#username");
const password = document.querySelector("#password");
const confirmation = document.querySelector("#confirm-password");
const feedback = document.querySelector("#login-error");
const submit = form.querySelector("button");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  submit.disabled = true;
  feedback.hidden = true;
  try {
    const credentials = { username: username.value.trim(), password: password.value };
    if (confirmation) credentials.confirm_password = confirmation.value;
    const response = await fetch(form.action, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-RAG-Browser": "1" },
      body: JSON.stringify(credentials),
    });
    if (response.ok) {
      window.location.replace("/");
      return;
    }
    const { detail } = await response.json();
    feedback.textContent = typeof detail === "string" ? detail : "Kiểm tra lại thông tin đã nhập.";
  } catch {
    feedback.textContent = "Không thể kết nối máy chủ. Vui lòng thử lại.";
  }
  feedback.hidden = false;
  submit.disabled = false;
  password.select();
});
