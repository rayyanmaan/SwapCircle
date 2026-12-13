import { itemsAPI } from './api'

describe('itemsAPI.getItems', () => {
  beforeEach(() => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers: { get: jest.fn().mockReturnValue('application/json') },
      json: async () => [],
    })
  })

  test('sends several sizes as repeated size params', async () => {
    await itemsAPI.getItems({ size: ['M', 'EU 42'], university: 'Minerva', campus: '' })
    const url = global.fetch.mock.calls[0][0]
    expect(url).toContain('/items/?')
    const params = new URLSearchParams(url.split('?')[1])
    expect(params.getAll('size')).toEqual(['M', 'EU 42'])
    expect(params.get('university')).toBe('Minerva')
    expect(params.has('campus')).toBe(false)
  })

  test('no filters means no query string', async () => {
    await itemsAPI.getItems({ size: [] })
    expect(global.fetch.mock.calls[0][0]).toMatch(/\/items\/$/)
  })
})
