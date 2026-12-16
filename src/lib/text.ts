/** Slices by code points: a plain `slice` can split an emoji and Telegram then rejects the whole message. */
export function clip(text: string, max: number): string {
  const chars = Array.from(text);
  return chars.length > max ? chars.slice(0, max).join("") : text;
}
