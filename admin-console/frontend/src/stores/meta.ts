import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { dataApi } from '../api'
import type { MetaData, ResourceMeta } from '../types'

export const useMetaStore = defineStore('meta', () => {
  const data = ref<MetaData | null>(null)
  const loading = ref(false)

  const resourceMap = computed<Record<string, ResourceMeta>>(() => {
    const map: Record<string, ResourceMeta> = {}
    for (const item of data.value?.resources || []) {
      map[item.key] = item
    }
    return map
  })

  const menuGroups = computed(() => {
    if (!data.value) return []
    return data.value.groups.map((group) => ({
      name: group.name,
      resources: group.resources
        .map((key) => resourceMap.value[key])
        .filter((item): item is ResourceMeta => Boolean(item))
    }))
  })

  async function load(force = false) {
    if (data.value && !force) return data.value
    loading.value = true
    try {
      data.value = await dataApi.meta()
      return data.value
    } finally {
      loading.value = false
    }
  }

  return { data, loading, resourceMap, menuGroups, load }
})
