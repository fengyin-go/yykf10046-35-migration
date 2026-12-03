import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, MigrationLink, MigrationStatus, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

export async function loadMigrationStatus(): Promise<MigrationStatus> {
  const response = await request('/api/migration/status')
  if (!response.ok) throw new Error('迁移状态读取失败')
  return await response.json()
}

export async function switchMigration(enabled: boolean): Promise<ActionResult> {
  const response = await request('/api/migration/switch', {
    method: 'POST',
    body: JSON.stringify({ enabled }),
  })
  return await response.json()
}

export async function backfillMigration(): Promise<ActionResult> {
  const response = await request('/api/migration/backfill', { method: 'POST' })
  return await response.json()
}

export async function loadMigrationLink(reviewId: number): Promise<MigrationLink> {
  const response = await request(`/api/review/${reviewId}/migration-link`)
  if (!response.ok) throw new Error('迁移联读取失败')
  return await response.json()
}

export async function bindReview(
  reviewId: number,
  identity: string,
  evidence: string,
): Promise<ActionResult> {
  const response = await request(`/api/review/${reviewId}/bind`, {
    method: 'POST',
    body: JSON.stringify({ 预测身份: identity, 证据: evidence }),
  })
  return await response.json()
}

export async function initiateFeedback(
  predictionId: number,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/prediction/${predictionId}/feedback`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}
