import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as api from '../services/api'

export const useAuthStore = defineStore('auth', () => {
  const configured = ref(false)
  const authenticated = ref(false)
  const loading = ref(false)
  const error = ref('')

  async function checkAuth() {
    loading.value = true
    error.value = ''
    try {
      const data = await api.getAuthStatus()
      configured.value = !!data.configured
      authenticated.value = data.configured ? !!data.authenticated : true
      return data
    } catch (err) {
      error.value = err.message || '认证状态检查失败'
      throw err
    } finally {
      loading.value = false
    }
  }

  async function login(password) {
    loading.value = true
    error.value = ''
    try {
      await api.login(password)
      authenticated.value = true
      return true
    } catch (err) {
      authenticated.value = false
      error.value = err.message || '登录失败'
      throw err
    } finally {
      loading.value = false
    }
  }

  async function logout() {
    loading.value = true
    error.value = ''
    try {
      await api.logout()
      authenticated.value = !configured.value
      return true
    } catch (err) {
      error.value = err.message || '退出失败'
      throw err
    } finally {
      loading.value = false
    }
  }

  return {
    configured,
    authenticated,
    loading,
    error,
    checkAuth,
    login,
    logout,
  }
})
