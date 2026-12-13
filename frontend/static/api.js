export async function request(path, {body, method = "GET", csrf, keepalive = false} = {}) {
  const headers = {Accept: "application/json"};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (csrf) headers["X-CSRF-Token"] = csrf;
  const response = await fetch(path, {
    method, headers, keepalive, cache: "no-store",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.status === 204) return null;
  const value = await response.json().catch(() => null);
  if (!response.ok) {
    const error = new Error(
      typeof value?.detail === "string" ? value.detail : "راجع الحقول المطلوبة."
    );
    error.status = response.status;
    throw error;
  }
  return value;
}

export function writeStatus(element, message, error = false) {
  element.textContent = message;
  element.classList.toggle("error", error);
}
