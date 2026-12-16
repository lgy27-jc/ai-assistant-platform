export interface Option {
  label: string
  value: string
}

export interface OptionsFrom {
  resource: string
  labelFields: string[]
}

export interface FieldMeta {
  key: string
  column: string
  label: string
  type: 'text' | 'textarea' | 'longtext' | 'number' | 'switch' | 'json' | 'datetime' | 'select'
  required: boolean
  readonly: boolean
  hidden: boolean
  inList: boolean
  options: Option[]
  optionsFrom?: OptionsFrom
  default?: unknown
  defaultMode?: string
  help?: string
  width?: number
  rows?: number
}

export interface FilterMeta {
  key: string
  label: string
  type: 'text' | 'select' | 'boolean'
  columns: string[]
  column: string | null
  options: Option[]
  optionsFrom?: OptionsFrom
}

export interface ResourceMeta {
  key: string
  table: string
  title: string
  group: string
  pk: string
  pkColumn: string
  idPrefix: string
  groupBy?: string | null
  fields: FieldMeta[]
  filters: FilterMeta[]
  orderBy: { column: string; direction: string }[]
}

export interface GroupMeta {
  name: string
  resources: string[]
}

export interface MetaData {
  resources: ResourceMeta[]
  groups: GroupMeta[]
  lookups: { resource: string; labelFields: string[] }[]
}

export interface PageResult {
  items: Row[]
  total: number
  page: number
  pageSize: number
}

export interface OverviewData {
  counts: Record<string, number>
  recentLeads: Row[]
  recentSessions: Row[]
}

export interface LookupResult {
  items: Option[]
}

export interface LoginResult {
  token: string
  tokenType: string
  expiresIn: number
  user: { username: string; displayName: string }
}

export type Row = Record<string, any>
