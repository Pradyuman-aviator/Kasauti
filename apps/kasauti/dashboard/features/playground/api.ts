export type Config = Record<string, unknown>
export type Scenario = {
  id: string
  title: string
  action: string
  expect: string
  hint?: string
  payload: {
    candidate?: Config
    profile: string
    pending_delete?: string[]
    strategy?: string
    tamper?: boolean
  }
}
export type Catalog = {
  presets: Scenario[]
  baselines: Record<string, { config: Config }>
  limits?: { verifications_per_10_min: number }
}
export type Outcome = {
  verdict: string
  corpus?: { requests: number }
  message?: string
  reasons?: {
    effect: string
    id?: string
    field?: string
    from?: unknown
    to?: unknown
    requests?: number
    count?: number
    of: number
    why?: string
    examples?: string[]
  }[]
  repair?: {
    options: {
      option: number
      revert: string[]
      kept: number
      of: number
      verdict: string
      candidate?: Config
    }[]
    note?: string
    guarantee?: string
  }
  inventory_size?: number
  effect?: number
  authorized_abs?: number
  target_examples?: string[]
  target_set_sha256?: string
  deployed?: boolean
  steps?: {
    step: string
    outcome: string
    reason?: string
    sha256?: string
    attestation?: string
    keyid?: string
    strategy?: string
  }[]
}

export function apiBase(override: string | null) {
  const configured = (window as Window & { KASAUTI_API?: string }).KASAUTI_API
  const url = new URL(
    override || configured || "/api/playground",
    location.href
  )
  if (
    !["http:", "https:"].includes(url.protocol) ||
    url.username ||
    url.password
  )
    throw Error("Invalid API address.")
  if (url.pathname === "/") url.pathname = "/api/playground"
  return url.origin + url.pathname.replace(/\/+$/, "")
}
export class RequestError extends Error {
  constructor(
    message: string,
    readonly retry = 0
  ) {
    super(message)
  }
}
export async function request(
  base: string,
  path: "presets",
  body?: undefined
): Promise<Catalog>
export async function request(
  base: string,
  path: "deploy" | "verify" | "scope",
  body: Config
): Promise<Outcome>
export async function request(base: string, path: string, body?: Config) {
  const res = await fetch(base + "/" + path, {
    credentials: "include",
    cache: "no-store",
    ...(body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {}),
  })
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const wait = Number(res.headers.get("retry-after") || data?.retry_after)
    throw new RequestError(
      String(
        data?.error ||
          (res.status === 503
            ? "Service unavailable. Try again later."
            : "Playground request failed (" + res.status + ").")
      ),
      Number.isFinite(wait) ? wait : 0
    )
  }
  if (
    path === "presets"
      ? !data?.presets?.length ||
        !Array.isArray(data.presets) ||
        !data.presets.every((p: Scenario) => p?.id && p.payload)
      : typeof data?.verdict !== "string"
  )
    throw Error("Invalid playground response. Check the API address.")
  return data
}

export function changes(base: unknown, draft: unknown) {
  const rows: string[] = []
  function compare(a: unknown, b: unknown, path: string) {
    if (a === b) return
    if (
      a &&
      b &&
      typeof a === "object" &&
      typeof b === "object" &&
      !Array.isArray(a) &&
      !Array.isArray(b)
    ) {
      for (const key of new Set([...Object.keys(a), ...Object.keys(b)]))
        compare(
          (a as Config)[key],
          (b as Config)[key],
          path ? path + "." + key : key
        )
    } else if (JSON.stringify(a) !== JSON.stringify(b)) {
      rows.push(
        path +
          "\n- " +
          (JSON.stringify(a) ?? "(absent)") +
          "\n+ " +
          (JSON.stringify(b) ?? "(removed)")
      )
    }
  }
  compare(base, draft, "")
  return rows
}
