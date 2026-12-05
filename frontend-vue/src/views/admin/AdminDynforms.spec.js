/**
 * @vitest-environment jsdom
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { createRouter, createMemoryHistory } from 'vue-router'
import en from '@/locales/en.json'
import AdminDynforms from './AdminDynforms.vue'

const { mockGet, mockDelete } = vi.hoisted(() => ({
  mockGet: vi.fn(),
  mockDelete: vi.fn(),
}))
vi.mock('@/services/api', () => ({
  default: { get: mockGet, post: vi.fn(), delete: mockDelete },
}))

vi.mock('@/composables/useToast', () => ({
  useToast: () => ({ success: vi.fn(), error: vi.fn() }),
}))

vi.mock('@/composables/useConfirm', () => ({
  useConfirm: () => ({ confirm: vi.fn(async () => true) }),
}))

function mountPage() {
  const i18n = createI18n({ legacy: false, locale: 'en', messages: { en } })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'Dashboard', component: { template: '<div />' } },
      { path: '/help', name: 'HelpCenter', component: { template: '<div />' } },
      { path: '/admin/dynforms', name: 'AdminDynforms', component: AdminDynforms },
      { path: '/admin/dynforms/:id', name: 'AdminDynformEditor', component: { template: '<div />' } },
    ],
  })
  return router.push({ name: 'AdminDynforms' }).then(() =>
    mount(AdminDynforms, { global: { plugins: [i18n, router] } }),
  )
}

describe('AdminDynforms', () => {
  beforeEach(() => {
    mockGet.mockReset()
    mockDelete.mockReset()
    mockGet.mockResolvedValue({
      data: {
        results: [{ id: 7, name: 'Exchange form', form_type: 'application', field_count: 3, description: '' }],
        count: 1,
        next: null,
        previous: null,
      },
    })
    mockDelete.mockResolvedValue({})
  })

  it('lists form types and opens the Vue visual builder', async () => {
    const wrapper = await mountPage()
    await flushPromises()
    expect(wrapper.get('[data-testid="dynforms-table"]').text()).toContain('Exchange form')
    expect(wrapper.get('[data-testid="dynforms-open-builder"]').attributes('href')).toBe('/admin/dynforms/7')
    expect(wrapper.find('[data-testid="dynforms-legacy-builder"]').exists()).toBe(false)
    expect(mockGet).toHaveBeenCalledWith(
      '/api/application-forms/form-types/',
      expect.objectContaining({ params: expect.objectContaining({ page: 1 }) }),
    )
  })

  it('shows shared pagination when form types span multiple pages', async () => {
    mockGet.mockResolvedValue({
      data: {
        results: Array.from({ length: 20 }, (_, i) => ({
          id: i + 1,
          name: `Form ${i + 1}`,
          form_type: 'application',
          field_count: 1,
          description: '',
        })),
        count: 21,
        next: 'http://test/api/application-forms/form-types/?page=2',
        previous: null,
      },
    })
    const wrapper = await mountPage()
    await flushPromises()
    expect(wrapper.text()).toContain(en.pagination.previous)
    expect(wrapper.text()).toContain(en.pagination.next)
    const ariaLabels = wrapper.find('ul.pagination').findAll('button').map((b) => b.attributes('aria-label'))
    expect(ariaLabels).toContain(en.pagination.previous)
    expect(ariaLabels).toContain(en.pagination.next)
    expect(ariaLabels).toContain(en.pagination.pageNumberAria.replace('{n}', '1'))
    expect(ariaLabels).toContain(en.pagination.pageNumberAria.replace('{n}', '2'))
  })

  it('resets to page one when filters change and can open later pages', async () => {
    mockGet.mockImplementation((_url, config) => {
      const page = config?.params?.page || 1
      if (page === 2) {
        return Promise.resolve({
          data: {
            results: [{ id: 21, name: 'Page two form', form_type: 'survey', field_count: 0, description: '' }],
            count: 21,
            next: null,
            previous: 'http://test/api/application-forms/form-types/?page=1',
          },
        })
      }
      return Promise.resolve({
        data: {
          results: Array.from({ length: 20 }, (_, i) => ({
            id: i + 1,
            name: `Form ${i + 1}`,
            form_type: 'application',
            field_count: 1,
            description: '',
          })),
          count: 21,
          next: 'http://test/api/application-forms/form-types/?page=2',
          previous: null,
        },
      })
    })

    const wrapper = await mountPage()
    await flushPromises()

    await wrapper.find('ul.pagination').findAll('button').find((b) => b.text() === '2').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Page two form')
    expect(mockGet).toHaveBeenCalledWith(
      '/api/application-forms/form-types/',
      expect.objectContaining({ params: expect.objectContaining({ page: 2 }) }),
    )

    await wrapper.get('select.form-select').setValue('survey')
    await flushPromises()
    expect(mockGet).toHaveBeenLastCalledWith(
      '/api/application-forms/form-types/',
      expect.objectContaining({
        params: expect.objectContaining({ page: 1, form_type: 'survey' }),
      }),
    )
  })

  it('moves to the previous page after deleting the last item on a page', async () => {
    mockGet
      .mockResolvedValueOnce({
        data: {
          results: Array.from({ length: 20 }, (_, i) => ({
            id: i + 1,
            name: `Form ${i + 1}`,
            form_type: 'application',
            field_count: 1,
            description: '',
          })),
          count: 21,
          next: 'http://test/api/application-forms/form-types/?page=2',
          previous: null,
        },
      })
      .mockResolvedValueOnce({
        data: {
          results: [{ id: 21, name: 'Only on page two', form_type: 'application', field_count: 0, description: '' }],
          count: 21,
          next: null,
          previous: 'http://test/api/application-forms/form-types/?page=1',
        },
      })
      .mockResolvedValueOnce({
        data: {
          results: Array.from({ length: 20 }, (_, i) => ({
            id: i + 1,
            name: `Form ${i + 1}`,
            form_type: 'application',
            field_count: 1,
            description: '',
          })),
          count: 20,
          next: null,
          previous: null,
        },
      })

    const wrapper = await mountPage()
    await flushPromises()
    await wrapper.find('ul.pagination').findAll('button').find((b) => b.text() === '2').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Only on page two')

    await wrapper.find('.btn-outline-danger').trigger('click')
    await flushPromises()
    expect(mockDelete).toHaveBeenCalledWith('/api/application-forms/form-types/21/')
    expect(mockGet).toHaveBeenLastCalledWith(
      '/api/application-forms/form-types/',
      expect.objectContaining({ params: expect.objectContaining({ page: 1 }) }),
    )
  })
})
