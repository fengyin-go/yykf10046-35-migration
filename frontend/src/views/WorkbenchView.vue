<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div v-if="meta.key === 'review'" class="migration-bar" data-testid="migration-bar">
      <span class="migration-state" :data-enabled="migration?.review_migration">
        迁移状态：{{ migration?.review_migration ? '已升版' : '已回滚' }}
      </span>
      <span>已绑定预测身份：{{ migration?.已绑定预测身份 ?? '—' }}</span>
      <span>旧引用待补证：{{ migration?.旧引用待补证 ?? '—' }}</span>
      <button class="btn" data-testid="migration-toggle" type="button" @click="toggleMigration">
        {{ migration?.review_migration ? '回滚' : '升版' }}
      </button>
      <button class="btn ghost" data-testid="migration-backfill" type="button" @click="runBackfill">
        回填旧引用
      </button>
    </div>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
            <button
              v-if="meta.key === 'review'"
              class="link"
              type="button"
              :data-testid="`migration-${row.id}`"
              @click="openMigration(row)"
            >
              迁移联
            </button>
            <button
              v-if="meta.key === 'prediction'"
              class="link"
              type="button"
              :data-testid="`feedback-${row.id}`"
              @click="openFeedback(row)"
            >
              发起纠错
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table></div>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in formFields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="meta.fields.slice(0, 3).includes(field)" />
        </label>
        <p v-if="meta.key === 'review'" class="modal-hint">
          旧单按案例编号填「预测编号」；新单可填「预测身份」（预测登记编号）直接绑定具体预测。
        </p>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="migrationLink" class="modal-backdrop" data-testid="migration-modal">
      <div class="modal">
        <h3>旧复核引用迁移联 #{{ migrationLink.review_id }}</h3>
        <dl class="link-facts">
          <dt>原编号（案例编号）</dt><dd>{{ migrationLink.预测编号 || '—' }}</dd>
          <dt>复核意见</dt><dd>{{ migrationLink.复核意见 || '—' }}</dd>
          <dt>最终类别</dt><dd>{{ migrationLink.最终类别 || '—' }}</dd>
          <dt>核对结果</dt><dd>{{ migrationLink.核对结果 }}</dd>
          <dt>绑定状态</dt><dd>{{ migrationLink.绑定状态 }}</dd>
          <dt>预测身份</dt><dd>{{ migrationLink.预测身份 || '—' }}</dd>
          <dt>迁移证据</dt><dd>{{ migrationLink.迁移证据 || '—' }}</dd>
        </dl>
        <table class="data-table candidate-table">
          <thead>
            <tr><th>登记编号</th><th>模型版本</th><th>预测类别</th><th>置信度</th><th>状态</th></tr>
          </thead>
          <tbody>
            <tr v-for="cand in migrationLink.candidates" :key="cand.id">
              <td>{{ cand.登记编号 }}</td>
              <td>{{ cand.模型版本 }}</td>
              <td>{{ cand.预测类别 }}</td>
              <td>{{ cand.置信度 }}</td>
              <td>{{ cand.status }}</td>
            </tr>
            <tr v-if="!migrationLink.candidates.length">
              <td colspan="5" class="empty-state">该案例编号下暂无预测回执</td>
            </tr>
          </tbody>
        </table>
        <form v-if="!migrationLink.预测身份 && migrationLink.migration_enabled" class="bind-form" @submit.prevent="submitBind">
          <label class="create-field">
            <span>绑定预测身份</span>
            <select v-model="bindIdentity" data-testid="bind-identity">
              <option value="" disabled>选择候选预测</option>
              <option v-for="cand in migrationLink.candidates" :key="cand.id" :value="cand.登记编号">
                {{ cand.登记编号 }}（{{ cand.模型版本 }}）
              </option>
            </select>
          </label>
          <label class="create-field">
            <span>迁移证据（同案多预测必填）</span>
            <input v-model="bindEvidence" data-testid="bind-evidence" placeholder="填写核对依据" />
          </label>
          <div class="page-actions">
            <button class="btn" type="button" @click="migrationLink = null">关闭</button>
            <button class="btn primary" data-testid="submit-bind" type="submit" :disabled="binding">
              {{ binding ? '绑定中…' : '补证绑定' }}
            </button>
          </div>
        </form>
        <p v-if="!migrationLink.预测身份 && !migrationLink.migration_enabled" class="modal-hint">
          迁移开关已回滚，补证绑定暂不可用；已写入的预测身份仍可查询。
        </p>
        <div v-if="migrationLink.预测身份 || !migrationLink.migration_enabled" class="page-actions">
          <button class="btn" type="button" @click="migrationLink = null">关闭</button>
        </div>
      </div>
    </div>

    <div v-if="feedbackTarget" class="modal-backdrop" data-testid="feedback-modal">
      <form class="modal" @submit.prevent="submitFeedback">
        <h3>从预测 {{ feedbackTarget.登记编号 }} 发起纠错</h3>
        <label class="create-field">
          <span>错误说明</span>
          <input v-model="feedbackValues.错误说明" data-testid="feedback-错误说明" required />
        </label>
        <label class="create-field">
          <span>正确类别</span>
          <input v-model="feedbackValues.正确类别" data-testid="feedback-正确类别" required />
        </label>
        <label class="create-field">
          <span>负责人</span>
          <input v-model="feedbackValues.负责人" data-testid="feedback-负责人" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="feedbackTarget = null">取消</button>
          <button class="btn primary" data-testid="submit-feedback" type="submit" :disabled="sendingFeedback">
            {{ sendingFeedback ? '提交中…' : '发起纠错' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  backfillMigration,
  bindReview,
  createEntry,
  downloadEntries,
  initiateFeedback,
  listEntries,
  loadMigrationLink,
  loadMigrationStatus,
  moduleMeta,
  runAction as applyAction,
  switchMigration,
} from '@/api/backend-service'
import type { EntryRow, MigrationLink, MigrationStatus } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const formFields = meta.fields.filter((field) => !(meta.readonlyFields ?? []).includes(field))
const migration = ref<MigrationStatus | null>(null)
const migrationLink = ref<MigrationLink | null>(null)
const bindIdentity = ref('')
const bindEvidence = ref('')
const binding = ref(false)
const feedbackTarget = ref<EntryRow | null>(null)
const feedbackValues = ref<Record<string, string>>({ 错误说明: '', 正确类别: '', 负责人: '' })
const sendingFeedback = ref(false)
const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === (meta.statuses.includes('已确认') ? '已确认' : meta.statuses[meta.statuses.length - 1])).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(formFields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

async function refreshMigration() {
  if (meta.key !== 'review') return
  try {
    migration.value = await loadMigrationStatus()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '迁移状态读取失败'
  }
}

async function toggleMigration() {
  if (!migration.value) return
  errorMessage.value = ''
  const result = await switchMigration(!migration.value.review_migration)
  if (!result.ok) {
    errorMessage.value = result.message
    return
  }
  await refreshMigration()
}

async function runBackfill() {
  errorMessage.value = ''
  const result = await backfillMigration()
  if (!result.ok) {
    errorMessage.value = result.message
    return
  }
  await Promise.all([refreshMigration(), reload()])
}

async function openMigration(row: EntryRow) {
  errorMessage.value = ''
  bindIdentity.value = ''
  bindEvidence.value = ''
  try {
    migrationLink.value = await loadMigrationLink(Number(row.id))
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '迁移联读取失败'
  }
}

async function submitBind() {
  if (!migrationLink.value) return
  binding.value = true
  errorMessage.value = ''
  try {
    const result = await bindReview(migrationLink.value.review_id, bindIdentity.value, bindEvidence.value)
    if (!result.ok) throw new Error(result.message)
    migrationLink.value = null
    await Promise.all([refreshMigration(), reload()])
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '补证绑定失败'
  } finally {
    binding.value = false
  }
}

function openFeedback(row: EntryRow) {
  feedbackValues.value = { 错误说明: '', 正确类别: '', 负责人: '' }
  errorMessage.value = ''
  feedbackTarget.value = row
}

async function submitFeedback() {
  if (!feedbackTarget.value) return
  sendingFeedback.value = true
  errorMessage.value = ''
  try {
    const result = await initiateFeedback(Number(feedbackTarget.value.id), feedbackValues.value)
    if (!result.ok) throw new Error(result.message)
    feedbackTarget.value = null
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '发起纠错失败'
  } finally {
    sendingFeedback.value = false
  }
}

let requestNumber = 0
async function reload() {
  const current = ++requestNumber
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    if (current !== requestNumber) return
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    if (current === requestNumber) errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

onMounted(() => {
  void reload()
  void refreshMigration()
})
</script>
