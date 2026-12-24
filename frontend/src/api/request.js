import axios from 'axios'
import { ElMessage } from 'element-plus'
import router from '@/router'

// axios 实例：统一 baseURL、超时、token 注入、错误处理
const request = axios.create({
  baseURL: '/api',
  timeout: 180000 // 调 Python RAG 答案生成较慢，超时给足
})

// 请求拦截：自动带 Bearer token
request.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 响应拦截：统一剥离 result<T>，code!=200 时提示
request.interceptors.response.use(
  (response) => {
    const res = response.data
    // 后端统一返回 result<T>: {code, message, data}
    if (res && typeof res === 'object' && 'code' in res) {
      if (res.code === 200) {
        return res.data
      }
      // 401 未登录/token 过期 → 清 token 跳登录
      if (res.code === 401) {
        localStorage.removeItem('token')
        localStorage.removeItem('userInfo')
        router.push('/login')
        ElMessage.error(res.message || '登录已过期，请重新登录')
        return Promise.reject(new Error(res.message))
      }
      ElMessage.error(res.message || '请求失败')
      return Promise.reject(new Error(res.message || '请求失败'))
    }
    return res
  },
  (error) => {
    // HTTP 层错误（如 401 由 Security 直接返回）
    const status = error.response?.status
    const msg = error.response?.data?.message || error.message || '网络错误'
    if (status === 401) {
      localStorage.removeItem('token')
      localStorage.removeItem('userInfo')
      router.push('/login')
      ElMessage.error('未登录或登录已过期')
    } else {
      ElMessage.error(msg)
    }
    return Promise.reject(error)
  }
)

export default request
