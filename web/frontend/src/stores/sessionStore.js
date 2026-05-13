import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import * as api from '../services/api'
import { useSettingsStore } from './settingsStore'

const DEFAULT_SESSION_LIMIT = 10

export const useSessionStore = defineStore('session', () => {
  const sessions = ref([])
  const selectedId = ref(null)
  const preview = ref(null)
  const loading = ref(false)
  const previewLoading = ref(false)
  const aiRewrite = ref(null)
  const aiRewriteLoading = ref(false)
  const lastError = ref(null)
  const activeTab = ref('codex')
  let _tabInitialized = false

  const codexSessions = computed(() => sessions.value.filter(s => s.format === 'codex'))
  const claudeSessions = computed(() => sessions.value.filter(s => s.format === 'claude_code'))
  const opencodeSessions = computed(() => sessions.value.filter(s => s.format === 'opencode'))

  const activeTabSessions = computed(() => {
    if (activeTab.value === 'codex') return codexSessions.value
    if (activeTab.value === 'opencode') return opencodeSessions.value
    return claudeSessions.value
  })

  async function fetchSessions(checkRefusal = false, forceRefresh = false) {
    loading.value = true
    try {
      const settingsStore = useSettingsStore()
      const skipCheck = !checkRefusal
      const requests = [
        api.getSessions(skipCheck, 'codex', forceRefresh, DEFAULT_SESSION_LIMIT),
      ]

      if (settingsStore.claudeCodeEnabled) {
        requests.push(api.getSessions(skipCheck, 'claude_code', forceRefresh, DEFAULT_SESSION_LIMIT))
      }
      if (settingsStore.opencodeEnabled) {
        requests.push(api.getSessions(skipCheck, 'opencode', forceRefresh, DEFAULT_SESSION_LIMIT))
      }

      const results = await Promise.all(requests)
      sessions.value = results.flatMap(result => result.sessions)

      if (!_tabInitialized) {
        _tabInitialized = true
        if (codexSessions.value.length > 0) {
          activeTab.value = 'codex'
        } else if (settingsStore.claudeCodeEnabled && claudeSessions.value.length > 0) {
          activeTab.value = 'claude_code'
        } else if (settingsStore.opencodeEnabled && opencodeSessions.value.length > 0) {
          activeTab.value = 'opencode'
        }
      }

      if (!selectedId.value && activeTabSessions.value.length > 0) {
        await selectSession(activeTabSessions.value[0].id)
      }
    } catch (error) {
      console.error('Failed to fetch sessions:', error)
      lastError.value = error.message || '加载会话列表失败'
    } finally {
      loading.value = false
    }
  }

  function setActiveTab(tab) {
    activeTab.value = tab
    const stillExists = activeTabSessions.value.find(s => s.id === selectedId.value)
    if (!stillExists) {
      selectedId.value = null
      preview.value = null
      aiRewrite.value = null
    }
  }

  async function selectSession(id) {
    selectedId.value = id
    preview.value = null
    aiRewrite.value = null

    previewLoading.value = true
    try {
      const data = await api.previewSession(id)
      preview.value = data
    } catch (error) {
      console.error('Failed to preview session:', error)
      lastError.value = error.message || '预览会话失败'
    } finally {
      previewLoading.value = false
    }
  }

  async function previewSession(id) {
    previewLoading.value = true
    try {
      const data = await api.previewSession(id || selectedId.value)
      preview.value = data
      return data
    } catch (error) {
      console.error('Failed to preview session:', error)
      throw error
    } finally {
      previewLoading.value = false
    }
  }

  async function requestAIRewrite(id) {
    aiRewriteLoading.value = true
    aiRewrite.value = null
    try {
      const data = await api.aiRewriteSession(id || selectedId.value)
      if (data.success) {
        aiRewrite.value = data
        if (preview.value && preview.value.changes.length > 0 && data.items) {
          for (const item of data.items) {
            const change = preview.value.changes.find(c => c.line_num === item.line_num)
            if (change) {
              change.replacement = item.replacement
              change._ai_generated = true
            }
          }
        }
      }
      return data
    } catch (error) {
      console.error('AI rewrite failed:', error)
      throw error
    } finally {
      aiRewriteLoading.value = false
    }
  }

  async function patchSession(id) {
    let replacements = null
    if (aiRewrite.value?.items?.length > 0) {
      replacements = aiRewrite.value.items.map(item => ({
        line_num: item.line_num,
        replacement_text: item.replacement
      }))
    }
    try {
      const data = await api.patchSession(id || selectedId.value, replacements)
      if (data.success) {
        aiRewrite.value = null
        await fetchSessions()
        const currentSession = sessions.value.find(s => s.id === selectedId.value)
        if (currentSession) {
          await previewSession(selectedId.value)
        }
      }
      return data
    } catch (error) {
      console.error('Failed to patch session:', error)
      throw error
    }
  }

  async function batchPatchSessions(sessionIds) {
    try {
      const data = await api.batchPatchSessions(sessionIds)
      await fetchSessions(true, true)

      if (selectedId.value && sessionIds.includes(selectedId.value)) {
        await previewSession(selectedId.value)
      }

      return data
    } catch (error) {
      console.error('Failed to batch patch sessions:', error)
      throw error
    }
  }

  async function listBackups(id) {
    return api.listBackups(id || selectedId.value)
  }

  async function restoreSession(id, backupFilename) {
    const data = await api.restoreSession(id || selectedId.value, backupFilename)
    if (data.success) {
      api.clearCache('sessions')
      await fetchSessions()
      if (selectedId.value) {
        await previewSession(selectedId.value)
      }
    }
    return data
  }

  function getSelectedSession() {
    return sessions.value.find(s => s.id === selectedId.value)
  }

  function resetState() {
    sessions.value = []
    selectedId.value = null
    preview.value = null
    aiRewrite.value = null
    lastError.value = null
    _tabInitialized = false
    activeTab.value = 'codex'
  }

  return {
    sessions,
    selectedId,
    preview,
    loading,
    previewLoading,
    aiRewrite,
    aiRewriteLoading,
    lastError,
    activeTab,
    codexSessions,
    claudeSessions,
    opencodeSessions,
    activeTabSessions,
    fetchSessions,
    setActiveTab,
    selectSession,
    previewSession,
    requestAIRewrite,
    patchSession,
    batchPatchSessions,
    listBackups,
    restoreSession,
    getSelectedSession,
    resetState,
  }
})
