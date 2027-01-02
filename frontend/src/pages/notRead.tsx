// A list that was not read must never look like an empty one (REV-1411): beside every picker and every «هنوز … نیست» of pages 24,
// 25 and 50 this says so. A list past the cap of the client is refused, never cut; that is said in its own words.
import { TooManyPages } from "../lib/paging";

interface Read { isError: boolean; error: unknown }

/** `what`: the lists in words («بازرسی‌های این لات»); `then`: what that means for the person. */
export function NotRead({ of, what, then }: { of: readonly Read[]; what: string; then?: string }) {
  const bad = of.filter((q) => q.isError);
  if (bad.length === 0) return null;
  const long = bad.every((q) => q.error instanceof TooManyPages);
  return <p className="notice notice--error" role="alert" data-testid="not-read">{what} {long ? "از حد این صفحه بیشتر است و نشان داده نمی‌شود" : "دریافت نشد"}{then ? `؛ ${then}` : ""}.</p>;
}
