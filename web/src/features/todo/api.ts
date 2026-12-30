import axios from 'axios'
import type {
  CreateTaskInput,
  TaskCollection,
  TaskGroups,
  TaskItem
} from './types'

function normalizeTask(task: TaskItem): TaskItem {
  return { ...task, repeatable: Boolean(task.repeatable) }
}

function normalizeCollection(collection: TaskCollection): TaskCollection {
  return {
    todayTask: collection.todayTask.map(normalizeTask),
    activeTask: collection.activeTask.map(normalizeTask)
  }
}

export async function fetchTaskCollection(parent?: number): Promise<TaskCollection> {
  const response = await axios.post<TaskCollection>('/item/getAll', { parent })
  return normalizeCollection(response.data)
}

export async function fetchTomatoTasks(): Promise<TaskGroups[]> {
  const response = await axios.post<TaskGroups[]>('/item/getTomato')
  return response.data.map((group) => ({
    self: normalizeTask(group.self),
    children: group.children.map(normalizeTask)
  }))
}

export async function createTask(input: CreateTaskInput): Promise<void> {
  await axios.post('/item/create', input)
}

export async function completeTask(id: number): Promise<boolean> {
  return (await axios.post<boolean>('/item/incUsedTime', { id })).data
}

export async function returnTaskToBacklog(id: number): Promise<boolean> {
  return (await axios.post<boolean>('/item/back', { id })).data
}

export async function removeTask(id: number): Promise<boolean> {
  return (await axios.post<boolean>('/item/remove', { id })).data
}

export async function moveTaskToToday(id: number): Promise<boolean> {
  return (await axios.post<boolean>('/item/toTodayTask', { id })).data
}

export async function increaseTaskEstimate(id: number): Promise<boolean> {
  return (await axios.post<boolean>('/item/incExpTime', { id })).data
}

export interface NoteDocument {
  content: string
  version: number
}

export async function fetchNoteDocument(id: number): Promise<NoteDocument> {
  return (await axios.post<NoteDocument>('/note/content', { id })).data
}

export async function fetchTaskTitle(id: number): Promise<string> {
  return (await axios.post<string>('/item/getTitle', { id })).data
}

export async function saveNoteContent(
  id: number,
  content: string,
  baseVersion: number
): Promise<number> {
  const response = await axios.post<{ success: boolean; version: number }>('/note/update', {
    id,
    content,
    baseVersion
  })
  return response.data.version
}
