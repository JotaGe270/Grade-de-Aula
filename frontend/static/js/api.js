export const state = {
  token: sessionStorage.getItem("t"),
  user: null,
};

let onUnauthorized = () => {};

export function setOnUnauthorized(callback) {
  onUnauthorized = callback;
}

export async function api(path, method = "GET", body) {
  const headers = {
    "Content-Type": "application/json",
    ...(state.token ? { Authorization: `Token ${state.token}` } : {}),
  };
  const response = await fetch(`/api/${path}`, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });

  if (response.status === 204) {
    return null;
  }

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && state.token) {
      onUnauthorized();
    }
    throw data;
  }
  return data;
}

export function errText(error) {
  if (typeof error === "string") {
    return error;
  }
  const message = Object.entries(error || {})
    .map(([key, value]) => {
      const prefix = ["detail", "non_field_errors"].includes(key) ? "" : `${key}: `;
      const items = []
        .concat(value)
        .map((item) => (typeof item === "object" ? JSON.stringify(item) : item))
        .join(" ");
      return prefix + items;
    })
    .join(" • ");
  return message || "Erro inesperado.";
}
