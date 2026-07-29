<template>
  <div>
    <el-page-header @back="$router.back()" content="候选人详情" style="margin-bottom: 20px;" />
    <el-empty description="候选人详情页 - 将在 Step 7/8 实现评分展示和审批功能" />
  </div>
</template>

<script setup>
import { useRoute } from 'vue-router'

const route = useRoute()
const candidateId = route.params.id
</script>
