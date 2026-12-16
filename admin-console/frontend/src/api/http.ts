import axios from 'axios'
import { ElMessage } from 'element-plus'

const TOKEN_KEY = 'admin_token'
const USER_KEY = 'admin_user'

const client = axios.create({
  baseURL: '/admin-api',
  timeout: 30000
})

client.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

client.interceptors.response.use(
  (response) => {
    const body = response.data
    if (body && typeof body.code === 'number') {
      if (body.code === 0) {
        return body.data
      }
      ElMessage.error(body.message || '请求失败')
      return Promise.reject(new Error(body.message || '请求失败'))
    }
    return body
  },
  (error) => {
    const body = error.response?.data
    const code = body?.code
    if (error.response?.status === 401 || code === 40100) {
      localStorage.removeItem(TOKEN_KEY)
      localStorage.removeItem(USER_KEY)
      if (window.location.pathname !== '/admin/login') {
        window.location.href = '/admin/login'
      }
      return Promise.reject(new Error(body?.message || '登录已失效'))
    }
    const message = body?.message || error.message || '网络异常'
    ElMessage.error(message)
    return Promise.reject(new Error(message))
  }
)

export function get<T>(url: string, params?: Record<string, unknown>): Promise<T> {
  return client.get(url, { params }) as unknown as Promise<T>
}

export function post<T>(url: string, data?: unknown): Promise<T> {
  return client.post(url, data) as unknown as Promise<T>
}

export function put<T>(url: string, data?: unknown): Promise<T> {
  return client.put(url, data) as unknown as Promise<T>
}

export function del<T>(url: string): Promise<T> {
  return client.delete(url) as unknown as Promise<T>
}

export { TOKEN_KEY, USER_KEY }
