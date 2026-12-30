import type { Department, Role } from '../types'

export const ROLE_LABEL: Record<Role, string> = { employee: 'Employee', admin: 'Administrator', developer: 'Developer / Reviewer', demo: 'Demo visitor' }
export const ALL_DEPARTMENTS: Department[] = ['HR & Benefits', 'IT Security', 'Finance', 'Operations']
export const MIN_PASSWORD = 12
