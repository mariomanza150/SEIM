/**
 * @vitest-environment jsdom
 */
import { describe, it, expect, afterEach } from 'vitest'
import { mount } from '@vue/test-utils'
import Pagination from './Pagination.vue'
import i18n from '@/i18n'

describe('Pagination', () => {
  let wrapper

  afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
  })

  function mountPagination(props = {}) {
    return mount(Pagination, {
      props: {
        count: 1000,
        pageSize: 10,
        currentPage: 50,
        canGoNext: true,
        canGoPrevious: true,
        ariaLabel: 'Test pagination',
        ...props,
      },
      global: { plugins: [i18n] },
    })
  }

  it('renders the full page window on wide layouts', () => {
    wrapper = mountPagination({ forceCompact: false })
    const buttons = wrapper.findAll('button.page-link')
    expect(buttons.length).toBeGreaterThan(3)
    expect(wrapper.find('[data-testid="pagination-status"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="pagination-previous"]').classes()).toContain(
      'seim-pagination__link',
    )
  })

  it('uses a compact prev/status/next layout on narrow screens', async () => {
    wrapper = mountPagination({ forceCompact: true })
    expect(wrapper.find('[data-testid="pagination-status"]').text()).toContain('50')
    expect(wrapper.find('[data-testid="pagination-status"]').text()).toContain('100')
    expect(wrapper.findAll('button.page-link')).toHaveLength(2)
    expect(wrapper.find('ul').classes()).toContain('seim-pagination__list--compact')

    await wrapper.get('[data-testid="pagination-next"]').trigger('click')
    expect(wrapper.emitted('page-change')?.[0]).toEqual([51])
  })

  it('keeps 44px tap classes on compact controls and disables edges', () => {
    wrapper = mountPagination({
      forceCompact: true,
      currentPage: 1,
      canGoPrevious: false,
      canGoNext: true,
    })
    const prev = wrapper.get('[data-testid="pagination-previous"]')
    const next = wrapper.get('[data-testid="pagination-next"]')
    expect(prev.attributes('disabled')).toBeDefined()
    expect(prev.classes()).toContain('seim-pagination__link')
    expect(next.classes()).toContain('seim-pagination__link')
    expect(prev.attributes('aria-label')).toBe(i18n.global.t('pagination.previous'))
    expect(next.attributes('aria-label')).toBe(i18n.global.t('pagination.next'))
  })
})
