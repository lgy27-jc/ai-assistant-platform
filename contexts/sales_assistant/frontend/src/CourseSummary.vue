<script setup lang="ts">
import { ref } from 'vue'
import type { Course } from './api'

defineProps<{ course: Course }>()
const coverFailed = ref(false)
</script>

<template>
  <div class="course">
    <img v-if="!coverFailed && course.coverUrl && /^https?:\/\//i.test(course.coverUrl)"
         :src="course.coverUrl" loading="lazy" referrerpolicy="no-referrer"
         alt="" width="96" height="54" @error="coverFailed = true">
    <div>
      <strong>{{ course.title }}</strong>
      <small>{{ course.durationMinutes ? `课程时长 ${course.durationMinutes} 分钟` : '课程时长待确认' }}</small>
      <p v-if="course.description">{{ course.description }}</p>
    </div>
  </div>
</template>

<style scoped>
.course { display: flex; align-items: flex-start; gap: 12px; overflow-wrap: anywhere; font-size: 14px; }
.message > .course { margin-top: 10px; padding: 12px; border: 1px solid #dfe6f3; border-radius: 10px; }
img { object-fit: cover; border-radius: 6px; }
small, p { display: block; color: #455777; margin: 4px 0 0; font-weight: 400; line-height: 1.55; }
@media (max-width: 560px) { .course { flex-direction: column; gap: 6px; } }
</style>
