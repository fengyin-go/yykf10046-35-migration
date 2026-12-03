/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
  /** 服务端维护的字段：列表展示但登记表单不填。 */
  readonlyFields?: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

/** 复核迁移看板与旧引用迁移联。 */
export type MigrationStatus = {
  review_migration: boolean
  复核总数: number
  已绑定预测身份: number
  旧引用待补证: number
}

export type PredictionBrief = {
  id: number
  登记编号: string
  案例编号: string
  模型版本: string
  预测类别: string
  置信度: string
  status: string
}

export type MigrationLink = {
  review_id: number
  登记编号: string
  预测编号: string
  复核人员: string
  复核意见: string
  最终类别: string
  status: string
  绑定状态: string
  预测身份: string
  迁移证据: string
  核对结果: string
  candidates: PredictionBrief[]
  bound_prediction: PredictionBrief | null
  migration_enabled: boolean
}
