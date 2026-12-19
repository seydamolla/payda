let key = "";
export function sessionHeaders(): Record<string, string> {
  const match = location.hash.match(/^#payda=([A-Za-z0-9_-]{43})$/);
  if (!key || match) {
    try {
      if (match) sessionStorage.setItem("payda-phone", match[1]);
      key = match?.[1] || sessionStorage.getItem("payda-phone") || "";
    } catch {
      key = match?.[1] || "";
    }
    if (match)
      history.replaceState(
        history.state,
        "",
        location.pathname + location.search,
      );
  }
  return key ? { "X-Payda-Session": key } : {};
}

export function isDesktopServer() {
  return (
    window.isSecureContext &&
    ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname)
  );
}
