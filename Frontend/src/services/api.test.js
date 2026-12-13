import { apiRequest } from './api'
import { setAccessToken, clearAccessToken } from './authToken'

describe('apiRequest', () => {
  beforeEach(() => {
    jest.clearAllMocks()
    delete process.env.NODE_ENV
    localStorage.clear()
    clearAccessToken()
  })

  test('includes Authorization header when token present', async () => {
    // Access token now lives in memory (XSS-safe), not localStorage
    setAccessToken('abc123')
    global.fetch = jest.fn().mockResolvedValueOnce({
      ok: true,
      status: 200,
      headers: { get: jest.fn().mockReturnValue('application/json') },
      json: async () => ({ hello: 'world' })
    })

    const res = await apiRequest('/test')
    expect(res).toEqual({ hello: 'world' })
    expect(global.fetch).toHaveBeenCalled()
    const callArgs = global.fetch.mock.calls[0]
    const headers = callArgs[1].headers
    expect(headers.Authorization).toBe('Bearer abc123')
  })

  test('throws formatted error for non-ok response with detail message', async () => {
    global.fetch = jest.fn().mockResolvedValueOnce({
      ok: false,
      headers: { get: jest.fn().mockReturnValue('application/json') },
      json: async () => ({ detail: 'Not found' }),
      status: 404,
      statusText: 'Not Found'
    })

    await expect(apiRequest('/missing')).rejects.toThrow('Not found')
  })

  test('handles network fetch TypeError with a friendly message', async () => {
    jest.spyOn(console, 'error').mockImplementation(() => {})
    global.fetch = jest.fn().mockImplementationOnce(() => { throw new TypeError('Failed to fetch') })
    await expect(apiRequest('/x')).rejects.toThrow(/can't reach SwapCircle right now/)
    console.error.mockRestore()
  })

  test('hides server error details behind a friendly message', async () => {
    jest.spyOn(console, 'error').mockImplementation(() => {})
    global.fetch = jest.fn().mockResolvedValueOnce({
      ok: false,
      headers: { get: jest.fn().mockReturnValue('application/json') },
      json: async () => ({ detail: 'Database not connected. Primary MongoDB failed (bad auth)' }),
      status: 503,
      statusText: 'Service Unavailable'
    })

    const err = await apiRequest('/items/').catch((e) => e)
    expect(err.message).toMatch(/Something went wrong on our end/)
    expect(err.message).not.toMatch(/MongoDB|Database/)
    expect(err.status).toBe(503)
    // Technical detail is still available for debugging
    expect(err.data.detail).toMatch(/MongoDB/)
    expect(console.error).toHaveBeenCalled()
    console.error.mockRestore()
  })
})

describe('apiRequest after the access token expires', () => {
  const json = (status, body) => ({
    ok: status >= 200 && status < 300,
    status,
    headers: { get: jest.fn().mockReturnValue('application/json') },
    json: async () => body,
  })

  beforeEach(() => {
    clearAccessToken()
    setAccessToken('expired')
  })

  test('requests that fail together share one refresh and all succeed', async () => {
    // Each refresh cookie works once (the server rotates it), like the real API.
    let refreshUsed = false
    global.fetch = jest.fn(async (url, options = {}) => {
      if (url.endsWith('/auth/refresh')) {
        if (refreshUsed) return json(401, { detail: 'invalid refresh token' })
        refreshUsed = true
        return json(200, { access_token: 'fresh' })
      }
      const auth = options.headers && options.headers.Authorization
      return auth === 'Bearer fresh' ? json(200, { ok: true }) : json(401, { detail: 'expired' })
    })

    const results = await Promise.all([
      apiRequest('/users/1/favorites'),
      apiRequest('/notifications'),
      apiRequest('/conversations/unread-count'),
    ])

    expect(results).toEqual([{ ok: true }, { ok: true }, { ok: true }])
    const refreshCalls = global.fetch.mock.calls.filter(([url]) => url.endsWith('/auth/refresh'))
    expect(refreshCalls).toHaveLength(1)
  })

  test('a later expiry starts a new refresh', async () => {
    global.fetch = jest.fn(async (url, options = {}) => {
      if (url.endsWith('/auth/refresh')) return json(200, { access_token: 'fresh' })
      const auth = options.headers && options.headers.Authorization
      return auth === 'Bearer fresh' ? json(200, { ok: true }) : json(401, { detail: 'expired' })
    })

    await apiRequest('/notifications')
    setAccessToken('expired')
    await apiRequest('/notifications')

    const refreshCalls = global.fetch.mock.calls.filter(([url]) => url.endsWith('/auth/refresh'))
    expect(refreshCalls).toHaveLength(2)
  })
})
