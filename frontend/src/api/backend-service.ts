import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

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

export type NutrientPeriodReport = {
  监测周期: string
  样品数: number
  硝酸盐合计: number
  硝酸盐平均: number | null
  零浓度样品数: number
  后补样品数: number
  重报剔除条数: number
  关联报告编号: number[]
  样品明细: SampleBrief[]
  重报明细: SampleBrief[]
  拒收登记: RejectionEntry[]
}

export type SampleBrief = {
  编号: number
  监测站点: string
  监测时间: string
  采样深度: string
  硝酸盐原始值: string | number
  硝酸盐实测值: number | null
  零浓度: boolean
  补报性质: string
  重报标记: boolean
  统计有效: boolean
  复核状态: string
  关联报告: { 报告编号: number; 报告标题: string; 报告状态: string } | null
}

export type RejectionEntry = {
  id: number
  拒收时间: string
  监测站点: string | null
  监测时间: string | null
  填报内容: Record<string, unknown>
  拒收原因: string[]
}

export async function fetchNutrientPeriod(cycle: string): Promise<NutrientPeriodReport> {
  const response = await request(`/api/nutrient_monitor/periods/${encodeURIComponent(cycle)}`)
  if (!response.ok) throw new Error('监测周期报告读取失败')
  return await response.json()
}

export async function fetchNutrientRejections(): Promise<{ items: RejectionEntry[] }> {
  const response = await request('/api/nutrient_monitor/rejections')
  if (!response.ok) throw new Error('拒收台账读取失败')
  return await response.json()
}

export type ReviewDetail = {
  报告: Record<string, string | number>
  送审快照: {
    监测周期: string
    样品数: number
    硝酸盐合计: number
    硝酸盐平均: number | null
    零浓度样品数: number
    重报剔除条数: number
    统计分母说明: string
    编制时缺样站点: string[]
    送审样品编号: number[]
  } | null
  当前周期统计: NutrientPeriodReport
  关联采样记录: SampleBrief[]
  后补样复核: SampleBrief[]
  复核记录: { 后补样品编号: number[]; 复核说明: string; 快照是否变更: boolean }[]
  差异说明: string[]
}

export async function fetchReviewDetail(reportId: number): Promise<ReviewDetail> {
  const response = await request(`/api/assessment_report/${reportId}/review`)
  if (!response.ok) throw new Error('评审详情读取失败')
  return await response.json()
}

export async function reviewLateSamples(
  reportId: number,
  action: string,
  remark?: string,
): Promise<ActionResult> {
  const response = await request(`/api/assessment_report/${reportId}/review`, {
    method: 'POST',
    body: JSON.stringify({ action, remark }),
  })
  return await response.json()
}
