/**
 * @vitest-environment jsdom
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import ProgramCompare from './ProgramCompare.vue'
import api from '@/services/api'
import i18n, { setAppLocale } from '@/i18n'

vi.mock('@/services/api', () => ({
  default: { get: vi.fn() },
}))

vi.mock('@/composables/useToast', () => ({
  useToast: () => ({ success: vi.fn(), error: vi.fn() }),
}))

const mockReplace = vi.fn()
const mockRoute = { name: 'ProgramCompare', query: {} }

vi.mock('vue-router', () => ({
  useRouter: () => ({ replace: mockReplace }),
  useRoute: () => mockRoute,
}))

function pagePayload(results, { next = null } = {}) {
  return { data: { results, next } }
}

describe('ProgramCompare', () => {
  beforeEach(() => {
    localStorage.clear()
    setAppLocale('en')
    vi.clearAllMocks()
    vi.useRealTimers()
    mockRoute.name = 'ProgramCompare'
    mockRoute.query = {}
    api.get.mockResolvedValue(
      pagePayload([
        { id: 1, name: 'Alpha Program', start_date: '2025-09-01', end_date: '2025-12-15' },
        { id: 2, name: 'Beta Program', start_date: '2026-01-10', end_date: '2026-05-01' },
      ]),
    )
  })

  afterEach(() => {
    setAppLocale('en')
    localStorage.clear()
    vi.useRealTimers()
  })

  it('shows translated page heading and picker label', async () => {
    const wrapper = mount(ProgramCompare, {
      global: {
        plugins: [i18n],
        stubs: { RouterLink: { template: '<a><slot /></a>' } },
      },
    })
    await flushPromises()
    expect(wrapper.text()).toContain('Compare programs')
    expect(wrapper.text()).toContain('Programs to compare (0 / 4)')
    expect(wrapper.find('[data-testid="program-compare-hint"]').text()).toContain(
      'Choose at least two programs',
    )
    expect(wrapper.text()).toContain('New application')
  })

  it('keeps date-only program dates on the same calendar day in negative offsets', async () => {
    api.get.mockResolvedValue(
      pagePayload([
        {
          id: 1,
          name: 'Alpha Program',
          start_date: '2027-01-15',
          end_date: '2027-06-01',
          application_open_date: '2026-11-01',
          application_deadline: '2026-12-15',
        },
        {
          id: 2,
          name: 'Beta Program',
          start_date: '2027-02-01',
          end_date: '2027-07-01',
        },
      ]),
    )
    const wrapper = mount(ProgramCompare, {
      global: {
        plugins: [i18n],
        stubs: { RouterLink: { template: '<a><slot /></a>' } },
      },
    })
    await flushPromises()
    const boxes = wrapper.findAll('input[type="checkbox"]')
    await boxes[0].setValue(true)
    await boxes[1].setValue(true)
    await flushPromises()
    const mobile = wrapper.get('[data-testid="program-compare-mobile"]')
    expect(mobile.text()).toMatch(/Jan/)
    expect(mobile.text()).toMatch(/15/)
    expect(mobile.text()).toMatch(/2027/)
    expect(mobile.text()).not.toMatch(/Jan 14/)
  })

  it('uses locale-aware loading spinner label before fetch completes', async () => {
    let resolveFetch
    api.get.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveFetch = resolve
        }),
    )
    const wrapper = mount(ProgramCompare, {
      global: {
        plugins: [i18n],
        stubs: { RouterLink: { template: '<a><slot /></a>' } },
      },
    })
    expect(wrapper.find('.placeholder-glow').exists()).toBe(true)
    expect(wrapper.text()).not.toContain('Alpha Program')
    resolveFetch({ data: { results: [], next: null } })
    await flushPromises()
    expect(wrapper.find('.spinner-border').exists()).toBe(false)
  })

  it('requests only the first options page on open without deep-link ids', async () => {
    api.get.mockResolvedValue(
      pagePayload(
        Array.from({ length: 20 }, (_, i) => ({
          id: i + 1,
          name: `Program ${i + 1}`,
          start_date: '2026-01-01',
          end_date: '2026-06-01',
        })),
        { next: 'http://example.test/api/programs/?page=2' },
      ),
    )
    mount(ProgramCompare, {
      global: {
        plugins: [i18n],
        stubs: { RouterLink: { template: '<a><slot /></a>' } },
      },
    })
    await flushPromises()
    expect(api.get).toHaveBeenCalledTimes(1)
    expect(api.get).toHaveBeenCalledWith('/api/programs/', {
      params: {
        is_active: true,
        ordering: 'name',
        page: 1,
        page_size: 20,
      },
    })
  })

  it('fetches deep-link program ids independently of the options page', async () => {
    mockRoute.query = { ids: '99,100' }
    api.get.mockImplementation((url) => {
      if (url === '/api/programs/99/') {
        return Promise.resolve({
          data: {
            id: 99,
            name: 'Deep Link Zulu',
            start_date: '2026-01-01',
            end_date: '2026-06-01',
          },
        })
      }
      if (url === '/api/programs/100/') {
        return Promise.resolve({
          data: {
            id: 100,
            name: 'Deep Link Yankee',
            start_date: '2026-02-01',
            end_date: '2026-07-01',
          },
        })
      }
      return Promise.resolve(
        pagePayload([
          { id: 1, name: 'Alpha Program', start_date: '2025-09-01', end_date: '2025-12-15' },
        ]),
      )
    })
    const wrapper = mount(ProgramCompare, {
      global: {
        plugins: [i18n],
        stubs: { RouterLink: { template: '<a><slot /></a>' } },
      },
    })
    await flushPromises()
    expect(api.get).toHaveBeenCalledWith('/api/programs/', {
      params: {
        is_active: true,
        ordering: 'name',
        page: 1,
        page_size: 20,
      },
    })
    expect(api.get).toHaveBeenCalledWith('/api/programs/99/')
    expect(api.get).toHaveBeenCalledWith('/api/programs/100/')
    expect(api.get).toHaveBeenCalledTimes(3)
    expect(wrapper.text()).toContain('Deep Link Zulu')
    expect(wrapper.text()).toContain('Deep Link Yankee')
    expect(wrapper.text()).toContain('Alpha Program')
  })

  it('resets options paging when searching and supports load more', async () => {
    vi.useFakeTimers()
    api.get.mockImplementation((_url, config) => {
      const page = config?.params?.page ?? 1
      const search = config?.params?.search
      if (search === 'gamma') {
        return Promise.resolve(
          pagePayload([{ id: 30, name: 'Gamma Program', start_date: '2026-01-01', end_date: '2026-06-01' }]),
        )
      }
      if (page === 1) {
        return Promise.resolve(
          pagePayload(
            [{ id: 1, name: 'Alpha Program', start_date: '2025-09-01', end_date: '2025-12-15' }],
            { next: 'http://example.test/api/programs/?page=2' },
          ),
        )
      }
      return Promise.resolve(
        pagePayload([{ id: 2, name: 'Beta Program', start_date: '2026-01-10', end_date: '2026-05-01' }]),
      )
    })
    const wrapper = mount(ProgramCompare, {
      global: {
        plugins: [i18n],
        stubs: { RouterLink: { template: '<a><slot /></a>' } },
      },
    })
    await flushPromises()
    expect(wrapper.text()).toContain('Alpha Program')
    expect(wrapper.find('[data-testid="program-compare-load-more"]').exists()).toBe(true)

    await wrapper.get('[data-testid="program-compare-load-more"]').trigger('click')
    await flushPromises()
    expect(api.get).toHaveBeenCalledWith('/api/programs/', {
      params: {
        is_active: true,
        ordering: 'name',
        page: 2,
        page_size: 20,
      },
    })
    expect(wrapper.text()).toContain('Beta Program')

    const beforeSearchCalls = api.get.mock.calls.length
    await wrapper.get('[data-testid="program-compare-search"]').setValue('gamma')
    await wrapper.get('[data-testid="program-compare-search"]').trigger('input')
    await vi.advanceTimersByTimeAsync(300)
    await flushPromises()
    expect(api.get.mock.calls.length).toBe(beforeSearchCalls + 1)
    expect(api.get).toHaveBeenLastCalledWith('/api/programs/', {
      params: {
        is_active: true,
        ordering: 'name',
        page: 1,
        page_size: 20,
        search: 'gamma',
      },
    })
    expect(wrapper.text()).toContain('Gamma Program')
    expect(wrapper.find('[data-testid="program-compare-load-more"]').exists()).toBe(false)
  })

  it('cancels pending query sync on unmount so destination routes stay untouched', async () => {
    vi.useFakeTimers()
    const wrapper = mount(ProgramCompare, {
      global: {
        plugins: [i18n],
        stubs: { RouterLink: { template: '<a><slot /></a>' } },
      },
    })
    await flushPromises()
    const boxes = wrapper.findAll('input[type="checkbox"]')
    await boxes[0].setValue(true)
    expect(mockReplace).not.toHaveBeenCalled()

    mockRoute.name = 'Dashboard'
    mockRoute.query = { tab: 'home' }
    wrapper.unmount()
    await vi.advanceTimersByTimeAsync(250)
    await flushPromises()
    expect(mockReplace).not.toHaveBeenCalled()
  })

  it('still syncs comparison ids to the query when staying on the page', async () => {
    vi.useFakeTimers()
    const wrapper = mount(ProgramCompare, {
      global: {
        plugins: [i18n],
        stubs: { RouterLink: { template: '<a><slot /></a>' } },
      },
    })
    await flushPromises()
    const boxes = wrapper.findAll('input[type="checkbox"]')
    await boxes[0].setValue(true)
    await boxes[1].setValue(true)
    await vi.advanceTimersByTimeAsync(250)
    await flushPromises()
    expect(mockReplace).toHaveBeenCalledWith({ query: { ids: '1,2' } })
  })
})
