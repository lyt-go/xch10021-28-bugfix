<template>
  <section class="page" data-module="nutrient-period-report">
    <header class="page-head">
      <div>
        <h2>营养盐监测周期报告</h2>
        <p class="page-desc">
          按监测周期汇总实际采样记录：数值 0 与可解析为 0 的历史文本均为实测零浓度，计入样品数和合计分母；
          同一样品重报只计一次；空白、未测和无效数字保留拒收原因，不进统计。
        </p>
      </div>
    </header>

    <form class="filter-bar" @submit.prevent="loadReport">
      <label class="filter-item">
        <span>监测周期</span>
        <input v-model="cycle" data-testid="period-cycle" placeholder="如 2026-11" required />
      </label>
      <button class="btn primary" data-testid="period-query" type="submit">生成周期报告</button>
    </form>

    <div v-if="report" class="report-body">
      <div class="stat-row">
        <article class="stat-card">
          <span class="stat-label">样品数（统计分母）</span>
          <strong class="stat-value" data-testid="period-sample-count">{{ report.样品数 }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">零浓度样品数</span>
          <strong class="stat-value" data-testid="period-zero-count">{{ report.零浓度样品数 }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">硝酸盐合计 (mg/L)</span>
          <strong class="stat-value" data-testid="period-nitrate-total">{{ report.硝酸盐合计 }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">硝酸盐平均 (mg/L)</span>
          <strong class="stat-value">{{ report.硝酸盐平均 ?? '—' }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">重报剔除条数</span>
          <strong class="stat-value">{{ report.重报剔除条数 }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">后补样品数</span>
          <strong class="stat-value">{{ report.后补样品数 }}</strong>
        </article>
      </div>

      <h3>入统样品明细（同站点/时间/深度只保留首条）</h3>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr>
            <th>编号</th><th>监测站点</th><th>监测时间</th><th>采样深度</th>
            <th>原始填报</th><th>解析实测值</th><th>零浓度</th><th>补报性质</th><th>复核状态</th><th>关联报告</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="sample in report.样品明细" :key="sample.编号" :data-testid="`period-sample-${sample.编号}`">
            <td>{{ sample.编号 }}</td>
            <td>{{ sample.监测站点 }}</td>
            <td>{{ sample.监测时间 }}</td>
            <td>{{ sample.采样深度 }}</td>
            <td>{{ sample.硝酸盐原始值 }}</td>
            <td>{{ sample.硝酸盐实测值 }}</td>
            <td>{{ sample.零浓度 ? '是（实测 0）' : '否' }}</td>
            <td>{{ sample.补报性质 }}</td>
            <td>{{ sample.复核状态 }}</td>
            <td>{{ sample.关联报告 ? `#${sample.关联报告.报告编号}《${sample.关联报告.报告标题}》` : '未关联' }}</td>
          </tr>
        </tbody>
      </table></div>

      <h3>重报记录（不计入分母）</h3>
      <div class="table-scroll"><table class="data-table">
        <thead><tr><th>编号</th><th>监测站点</th><th>监测时间</th><th>采样深度</th><th>说明</th></tr></thead>
        <tbody>
          <tr v-for="sample in report.重报明细" :key="sample.编号" :data-testid="`period-dup-${sample.编号}`">
            <td>{{ sample.编号 }}</td>
            <td>{{ sample.监测站点 }}</td>
            <td>{{ sample.监测时间 }}</td>
            <td>{{ sample.采样深度 }}</td>
            <td>与首报为同一样品，统计只计一次，未按缺测扣除</td>
          </tr>
          <tr v-if="!report.重报明细.length"><td colspan="5" class="empty-state">本周期无重报</td></tr>
        </tbody>
      </table></div>

      <h3>拒收台账（空白 / 未测 / 无效数字）</h3>
      <div class="table-scroll"><table class="data-table">
        <thead><tr><th>编号</th><th>拒收时间</th><th>站点</th><th>填报内容</th><th>拒收原因</th></tr></thead>
        <tbody>
          <tr v-for="item in report.拒收登记" :key="item.id" :data-testid="`rejection-${item.id}`">
            <td>{{ item.id }}</td>
            <td>{{ item.拒收时间 }}</td>
            <td>{{ item.监测站点 ?? '—' }}</td>
            <td>{{ JSON.stringify(item.填报内容) }}</td>
            <td>{{ item.拒收原因.join('；') }}</td>
          </tr>
          <tr v-if="!report.拒收登记.length"><td colspan="5" class="empty-state">暂无拒收记录</td></tr>
        </tbody>
      </table></div>
    </div>

    <footer class="page-foot">
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { ref } from 'vue'

import { fetchNutrientPeriod } from '@/api/backend-service'
import type { NutrientPeriodReport } from '@/api/backend-service'

const cycle = ref('2026-11')
const report = ref<NutrientPeriodReport | null>(null)
const errorMessage = ref('')

async function loadReport() {
  errorMessage.value = ''
  try {
    report.value = await fetchNutrientPeriod(cycle.value.trim())
  } catch (error) {
    report.value = null
    errorMessage.value = error instanceof Error ? error.message : '周期报告读取失败'
  }
}
</script>
