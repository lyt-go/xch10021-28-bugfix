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
              v-if="meta.key === 'assessment_report'"
              class="link"
              type="button"
              :data-testid="`review-${row.id}`"
              @click="openReview(Number(row.id))"
            >
              评审详情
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
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="meta.fields.slice(0, 3).includes(field)" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="review" class="modal-backdrop" data-testid="review-modal">
      <div class="modal review-modal">
        <h3>评审详情 · {{ review.报告['报告标题'] }}</h3>

        <section class="review-block">
          <h4>已送审监测周期快照（冻结）</h4>
          <p v-if="!review.送审快照" class="error-text">报告尚未提交，暂无冻结快照</p>
          <ul v-else class="review-list" data-testid="review-snapshot">
            <li>监测周期：{{ review.送审快照.监测周期 }}</li>
            <li>统计分母：{{ review.送审快照.统计分母说明 }}</li>
            <li>样品数：{{ review.送审快照.样品数 }}（含零浓度 {{ review.送审快照.零浓度样品数 }} 条，重报剔除 {{ review.送审快照.重报剔除条数 }} 条）</li>
            <li>硝酸盐合计：{{ review.送审快照.硝酸盐合计 }} mg/L</li>
            <li>送审样品编号：{{ review.送审快照.送审样品编号.join('、') }}</li>
            <li>编制时缺样站点：{{ review.送审快照.编制时缺样站点.join('、') || '无' }}</li>
          </ul>
        </section>

        <section class="review-block">
          <h4>当前周期实际采样统计（含后补样）</h4>
          <ul class="review-list" data-testid="review-current">
            <li>当前样品数：{{ review.当前周期统计.样品数 }}，后补样 {{ review.当前周期统计.后补样品数 }} 条</li>
            <li>硝酸盐合计：{{ review.当前周期统计.硝酸盐合计 }} mg/L，零浓度 {{ review.当前周期统计.零浓度样品数 }} 条</li>
          </ul>
          <ul class="review-list">
            <li v-for="note in review.差异说明" :key="note" class="review-diff">{{ note }}</li>
          </ul>
        </section>

        <section class="review-block">
          <h4>关联实际采样记录</h4>
          <table class="data-table">
            <thead>
              <tr><th>编号</th><th>站点</th><th>原始值</th><th>实测值</th><th>性质</th><th>复核状态</th><th>关联报告</th></tr>
            </thead>
            <tbody>
              <tr v-for="sample in review.关联采样记录" :key="sample.编号" :data-testid="`review-sample-${sample.编号}`">
                <td>{{ sample.编号 }}</td>
                <td>{{ sample.监测站点 }}</td>
                <td>{{ sample.硝酸盐原始值 }}</td>
                <td>{{ sample.硝酸盐实测值 }}</td>
                <td>{{ sample.补报性质 }}{{ sample.重报标记 ? '（重报）' : '' }}</td>
                <td>{{ sample.复核状态 }}</td>
                <td>{{ sample.关联报告 ? `#${sample.关联报告.报告编号} ${sample.关联报告.报告状态}` : '—' }}</td>
              </tr>
            </tbody>
          </table>
        </section>

        <section class="review-block">
          <h4>后补样复核去向</h4>
          <p v-if="!review.后补样复核.length">本周期暂无后补样。</p>
          <ul v-else class="review-list">
            <li v-for="sample in review.后补样复核" :key="sample.编号" :data-testid="`late-sample-${sample.编号}`">
              编号 {{ sample.编号 }}（{{ sample.监测站点 }}，实测 {{ sample.硝酸盐实测值 }} mg/L）→ {{ sample.复核状态 }}
            </li>
          </ul>
          <label class="create-field">
            <span>复核说明</span>
            <input v-model="reviewRemark" data-testid="review-remark" placeholder="确认后补实测的审查意见" />
          </label>
        </section>

        <div class="page-actions">
          <button class="btn" type="button" @click="review = null">关闭</button>
          <button class="btn primary" data-testid="review-confirm" type="button" :disabled="reviewing" @click="confirmReview">
            {{ reviewing ? '提交中…' : '复核后补样' }}
          </button>
        </div>
      </div>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="receiptMessage" class="receipt-text" data-testid="receipt">{{ receiptMessage }}</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  createEntry,
  downloadEntries,
  fetchReviewDetail,
  listEntries,
  moduleMeta,
  reviewLateSamples,
  runAction as applyAction,
} from '@/api/backend-service'
import type { ReviewDetail } from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const receiptMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const review = ref<ReviewDetail | null>(null)
const reviewRemark = ref('')
const reviewing = ref(false)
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
  receiptMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  receiptMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  receiptMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    receiptMessage.value = result.message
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
  receiptMessage.value = ''
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    receiptMessage.value = result.message
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

async function openReview(reportId: number) {
  errorMessage.value = ''
  try {
    review.value = await fetchReviewDetail(reportId)
    reviewRemark.value = ''
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '评审详情读取失败'
  }
}

async function confirmReview() {
  if (!review.value) return
  reviewing.value = true
  errorMessage.value = ''
  try {
    const result = await reviewLateSamples(
      Number(review.value.报告.id),
      '复核后补样',
      reviewRemark.value,
    )
    if (!result.ok) throw new Error(result.message)
    receiptMessage.value = result.message
    review.value = await fetchReviewDetail(Number(review.value.报告.id))
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '复核失败'
  } finally {
    reviewing.value = false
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

onMounted(reload)
</script>
