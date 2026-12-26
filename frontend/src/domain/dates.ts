export function formatDate(isoDate: string): string {
  return isoDate.split("-").reverse().join("/");
}

export function today(): string {
  const now = new Date();
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
  return now.toISOString().slice(0, 10);
}
