import type { RepairOption } from "@/types"
import { VerdictBadge } from "@/dashboard/components/dashboard/evidence-ui"

export function RepairList({ options }: { options: RepairOption[] }) {
  if (!options.length) return <p>No repair options recorded.</p>
  return (
    <ul className="divide-y divide-[var(--ks-line)] text-sm">
      {options.map((item) => (
        <li
          key={item.option}
          className="flex flex-wrap items-center justify-between gap-3 py-4"
        >
          <div className="min-w-0 flex-1 basis-56">
            <p className="font-medium wrap-anywhere">
              {item.revert?.length ? (
                <>
                  Revert <code>{item.revert.join(", ")}</code>
                </>
              ) : (
                (item.title ?? `Option ${item.option}`)
              )}
            </p>
            {item.summary && <p>{item.summary}</p>}
            {item.kept != null && item.of != null && (
              <p className="mt-1 text-muted-foreground">
                {item.kept} of {item.of} edits kept
              </p>
            )}
          </div>
          {item.verdict && <VerdictBadge verdict={item.verdict} />}
        </li>
      ))}
    </ul>
  )
}
