import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import type { AskStage } from '../services/api'
import type { Citation, ChatResponse, DepartmentScope } from '../types'

export interface Turn {
  id: string
  question: string
  response?: ChatResponse
  error?: string
  stage?: AskStage
  pending: boolean
}

interface WorkspaceState {
  department: DepartmentScope
  setDepartment: (d: DepartmentScope) => void
  turns: Turn[]
  setTurns: React.Dispatch<React.SetStateAction<Turn[]>>
  newQuery: () => void
  citation: Citation | null
  openCitation: (c: Citation | null) => void
  historyVersion: number
  bumpHistory: () => void
}

const Ctx = createContext<WorkspaceState | null>(null)

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [department, setDepartment] = useState<DepartmentScope>('All')
  const [turns, setTurns] = useState<Turn[]>([])
  const [citation, openCitation] = useState<Citation | null>(null)
  const [historyVersion, setHistoryVersion] = useState(0)
  const newQuery = useCallback(() => {
    setTurns([])
    openCitation(null)
  }, [])
  const bumpHistory = useCallback(() => setHistoryVersion((v) => v + 1), [])
  const value = useMemo(
    () => ({ department, setDepartment, turns, setTurns, newQuery, citation, openCitation, historyVersion, bumpHistory }),
    [department, turns, newQuery, citation, historyVersion, bumpHistory],
  )
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

 
export function useWorkspace() {
  const ctx = useContext(Ctx)
  if (!ctx) throw new Error('useWorkspace must be used inside WorkspaceProvider')
  return ctx
}
