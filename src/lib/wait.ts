export function wait(ms: number): Promise<void> {
  const s = (globalThis as any).scheduler;
  if (s && typeof s.wait === "function") return s.wait(ms);
  return new Promise((resolve) => setTimeout(resolve, ms));
}
