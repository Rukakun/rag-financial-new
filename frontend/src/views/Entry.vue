<script setup lang="ts">
import { useRoute } from 'vue-router'
const route = useRoute()
</script>

<template>
  <main class="entry">
    <h1>{{ route.meta.title }}</h1>
    <p>此功能尚未开放。</p>
    <RouterLink to="/">查看模拟年报问答</RouterLink>
  </main>
</template>
