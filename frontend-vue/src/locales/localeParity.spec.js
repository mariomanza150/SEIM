import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const here = dirname(fileURLToPath(import.meta.url))
const en = JSON.parse(readFileSync(join(here, 'en.json'), 'utf8'))
const es = JSON.parse(readFileSync(join(here, 'es.json'), 'utf8'))

const PLACEHOLDER_RE = /\{([^{}]+)\}/g

function flatten(obj, prefix = '', out = {}) {
  if (obj && typeof obj === 'object' && !Array.isArray(obj)) {
    for (const [key, value] of Object.entries(obj)) {
      const path = prefix ? `${prefix}.${key}` : key
      flatten(value, path, out)
    }
  } else if (Array.isArray(obj)) {
    obj.forEach((value, idx) => flatten(value, `${prefix}[${idx}]`, out))
  } else {
    out[prefix] = obj == null ? '' : String(obj)
  }
  return out
}

function placeholders(text) {
  return new Set([...(String(text).matchAll(PLACEHOLDER_RE))].map((m) => m[1]))
}

describe('ES/EN locale key parity', () => {
  const flatEn = flatten(en)
  const flatEs = flatten(es)

  it('has the same keys in en.json and es.json', () => {
    const onlyEn = Object.keys(flatEn).filter((k) => !(k in flatEs)).sort()
    const onlyEs = Object.keys(flatEs).filter((k) => !(k in flatEn)).sort()
    expect(onlyEn, `missing in es: ${onlyEn.slice(0, 20).join(', ')}`).toEqual([])
    expect(onlyEs, `missing in en: ${onlyEs.slice(0, 20).join(', ')}`).toEqual([])
  })

  it('keeps interpolation placeholders aligned', () => {
    const mismatches = []
    for (const key of Object.keys(flatEn)) {
      if (!(key in flatEs)) continue
      const pe = placeholders(flatEn[key])
      const ps = placeholders(flatEs[key])
      if (pe.size !== ps.size || [...pe].some((p) => !ps.has(p))) {
        mismatches.push(`${key}: en=[${[...pe].sort()}] es=[${[...ps].sort()}]`)
      }
    }
    expect(mismatches, mismatches.slice(0, 20).join('\n')).toEqual([])
  })
})
