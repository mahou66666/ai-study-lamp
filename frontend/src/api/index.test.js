import { beforeEach, describe, expect, it, vi } from 'vitest'

function jsonResponse(body, ok = true, status = 200) {
  return {
    ok,
    status,
    json: vi.fn().mockResolvedValue(body),
  }
}

describe('API client', () => {
  beforeEach(() => {
    vi.resetModules()
    vi.stubGlobal('fetch', vi.fn())
  })

  it('unwraps APIResponse.data', async () => {
    fetch.mockResolvedValue(jsonResponse({
      code: 0,
      data: { state: 'focus' },
      message: 'ok',
    }))
    const { getStudyStatus } = await import('./index.js')

    await expect(getStudyStatus()).resolves.toEqual({ state: 'focus' })
  })

  it('rejects non-zero business codes', async () => {
    fetch.mockResolvedValue(jsonResponse({
      code: 40901,
      data: null,
      message: '学习会话已在进行中',
    }))
    const { startStudy } = await import('./index.js')

    await expect(startStudy()).rejects.toThrow('学习会话已在进行中')
  })

  it('persists the started session id into AI chat requests', async () => {
    fetch
      .mockResolvedValueOnce(jsonResponse({
        code: 0,
        data: { sessionId: 7, state: 'focus' },
        message: 'ok',
      }))
      .mockResolvedValueOnce(jsonResponse({
        code: 0,
        data: { suggestion: '休息一下' },
        message: 'ok',
      }))
    const { chatWithAI, startStudy } = await import('./index.js')

    await startStudy()
    await chatWithAI('我有点累')

    const body = JSON.parse(fetch.mock.calls[1][1].body)
    expect(body).toMatchObject({ message: '我有点累', sessionId: 7 })
  })

  it('calls the real study state endpoint', async () => {
    fetch.mockResolvedValue(jsonResponse({
      code: 0,
      data: { state: 'relax' },
      message: 'ok',
    }))
    const { updateStudyState } = await import('./index.js')

    await updateStudyState('relax')

    expect(fetch).toHaveBeenCalledWith(
      '/api/study/state?state=relax',
      expect.objectContaining({ method: 'POST' }),
    )
  })
})
