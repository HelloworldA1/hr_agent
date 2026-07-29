import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/',
    redirect: '/dashboard'
  },
  {
    path: '/dashboard',
    name: 'Dashboard',
    component: () => import('../views/Dashboard.vue')
  },
  {
    path: '/positions',
    name: 'Positions',
    component: () => import('../views/Positions.vue')
  },
  {
    path: '/reply-templates',
    name: 'ReplyTemplates',
    component: () => import('../views/ReplyTemplates.vue')
  },
  {
    path: '/candidates',
    name: 'Candidates',
    component: () => import('../views/Candidates.vue')
  },
  {
    path: '/candidates/:id',
    name: 'CandidateDetail',
    component: () => import('../views/CandidateDetail.vue')
  },
  {
    path: '/calendar',
    name: 'Calendar',
    component: () => import('../views/Calendar.vue')
  },
  {
    path: '/settings',
    name: 'Settings',
    component: () => import('../views/Settings.vue')
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

export default router
