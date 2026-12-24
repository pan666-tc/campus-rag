import request from './request'

// 注册
export function register(data) {
  return request.post('/auth/register', data)
}

// 登录，返回 { token, userId, username, nickname }
export function login(data) {
  return request.post('/auth/login', data)
}
