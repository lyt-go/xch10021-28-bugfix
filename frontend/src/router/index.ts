import { createRouter, createWebHistory } from 'vue-router'

import NutrientReportView from '@/views/NutrientReportView.vue'
import Overview from '@/views/Overview.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/nutrient_monitor/period-report', name: 'nutrient-period', component: NutrientReportView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
