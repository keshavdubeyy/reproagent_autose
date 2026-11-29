export function dur(sec: number | null | undefined): string {
  if (sec == null) return "—"
  const s = Math.max(0, Math.floor(sec)), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60
  return h ? `${h} h ${String(m).padStart(2, "0")} min` : m ? `${m} min ${String(r).padStart(2, "0")} s` : `${r} s`
}
const pad = (n: number) => String(n).padStart(2, "0")
export function clock(t: number | null | undefined, withDay = false, withSec = false): string {
  if (t == null) return "—"
  const d = new Date(t * 1000)
  const day = withDay ? d.toLocaleDateString("en-GB", { weekday: "short" }) + " " : ""
  return `${day}${pad(d.getHours())}:${pad(d.getMinutes())}${withSec ? ":" + pad(d.getSeconds()) : ""}`
}
export const pct = (a: number, b: number, digits = 0) => (b ? ((100 * a) / b).toFixed(digits) : "0")
export function durShort(sec: number | null | undefined): string {
  if (sec == null) return "—"
  const s = Math.max(0, Math.floor(sec)), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60
  return h ? `${h}h ${String(m).padStart(2, "0")}m` : m ? `${m}m ${String(r).padStart(2, "0")}s` : `${r}s`
}
