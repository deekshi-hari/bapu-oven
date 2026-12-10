import { useState, type FormEvent } from 'react'

import { useSaveCategory } from '../../api/catalog.ts'
import type { Category } from '../../api/catalogTypes.ts'
import Button from '../../components/ui/Button.tsx'
import Dialog from '../../components/ui/Dialog.tsx'
import TextField from '../../components/ui/TextField.tsx'
import { useToast } from '../../components/ui/toastContext.ts'
import { errorMessage, fieldErrorsFrom } from '../../lib/errors.ts'

/**
 * Add a category, or rename one (`category` given). New categories go last in
 * the tab order. The name must be unique (the server answers DUPLICATE_NAME).
 */
export default function CategoryDialog({
  open,
  onClose,
  category,
}: {
  open: boolean
  onClose: () => void
  category?: Category
}) {
  const save = useSaveCategory()
  const toast = useToast()
  const [name, setName] = useState(category?.name ?? '')
  const errors = fieldErrorsFrom(save.error)

  function close() {
    save.reset()
    onClose()
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    save.mutate(
      { id: category?.id, name },
      {
        onSuccess: (saved) => {
          toast.show({ title: category ? 'Category renamed' : 'Category added', message: saved.name })
          close()
        },
      },
    )
  }

  return (
    <Dialog
      open={open}
      onClose={close}
      title={category ? 'Rename category' : 'Add a category'}
      description={category ? undefined : 'It becomes a new tab on the billing screens, after the others.'}
    >
      <form onSubmit={submit} className="space-y-5">
        <TextField
          label="Name"
          value={name}
          autoFocus
          maxLength={80}
          placeholder="e.g. Sweets"
          onChange={(e) => setName(e.target.value)}
          error={errors.name ?? (save.isError && !errors.name ? errorMessage(save.error) : undefined)}
        />
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button type="button" variant="secondary" size="md" onClick={close}>
            Cancel
          </Button>
          <Button type="submit" size="md" loading={save.isPending} loadingText="Saving…">
            {category ? 'Save' : 'Add category'}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
