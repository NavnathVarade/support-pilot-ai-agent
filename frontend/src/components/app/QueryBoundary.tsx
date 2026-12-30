import type { UseQueryResult } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { ErrorState, LoadingSkeleton } from '@/components/ui'
import { errorOf } from '@/lib/api'

/** Shared loading and error behaviour for every data-driven page. */
export function QueryBoundary<T>({ query, children, rows }: { query: UseQueryResult<T>; children: (data: T) => ReactNode; rows?: number }) {
  if (query.isPending) return <LoadingSkeleton rows={rows} />
  if (query.isError) return <ErrorState message={errorOf(query.error).message} onRetry={() => void query.refetch()} />
  return <>{children(query.data)}</>
}
