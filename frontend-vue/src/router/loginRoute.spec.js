/**
 * @vitest-environment jsdom
 */
import { describe, it, expect } from 'vitest'
import router from './index.js'

describe('Login route lazy components', () => {
  it('resolves AuthLayout and Login default exports for /login', async () => {
    const matched = router.resolve('/login').matched
    expect(matched.length).toBeGreaterThanOrEqual(2)

    const modules = await Promise.all(
      matched.map(async (record) => {
        const raw = record.components?.default
        expect(typeof raw).toBe('function')
        return raw()
      }),
    )

    for (const mod of modules) {
      expect(mod).toBeTruthy()
      expect(mod.default).toBeTruthy()
    }
  })
})
