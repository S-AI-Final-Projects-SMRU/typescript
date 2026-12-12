// Module-private node storing direct links so pointer updates stay explicit.
class Node<T> {
  public readonly value: T
  public next: Node<T> | undefined
  public prev: Node<T> | undefined

  constructor(value: T) {
    this.value = value
  }
}

// Invariant: `head` is the push/pop end (`head.prev === undefined`),
// `tail` is the unshift/shift end (`tail.next === undefined`), and removing
// the sole remaining node resets both `head` and `tail` to `undefined`.
export class LinkedList<T> {
  private head: Node<T> | undefined
  private tail: Node<T> | undefined

  public pop(): T | undefined {
    if (!this.head) {
      return undefined
    }

    const value = this.head.value
    this.head = this.head.next
    if (this.head) {
      this.head.prev = undefined
    } else {
      this.head = this.tail = undefined
    }

    return value
  }

  public push(value: T): void {
    if (this.head) {
      const newHead = new Node<T>(value)
      newHead.next = this.head
      this.head.prev = newHead
      this.head = newHead
    } else {
      this.head = new Node<T>(value)
      this.tail = this.head
    }
  }

  public shift(): T | undefined {
    if (!this.tail) {
      return undefined
    }

    const value = this.tail.value
    this.tail = this.tail.prev
    if (this.tail) {
      this.tail.next = undefined
    } else {
      this.head = this.tail = undefined
    }

    return value
  }

  public unshift(value: T): void {
    if (this.tail) {
      const newTail = new Node<T>(value)
      newTail.prev = this.tail
      this.tail.next = newTail
      this.tail = newTail
    } else {
      this.tail = new Node<T>(value)
      this.head = this.tail
    }
  }

  public count(): number {
    let count = 0
    let element: Node<T> | undefined = this.head

    while (this.head && element) {
      count++
      element = element.next
    }
    return count
  }

  public delete(value: T): void {
    let element = this.head
    while (element) {
      if (element.value === value) {
        const nextNode = element.next
        const prevNode = element.prev

        if (nextNode) {
          nextNode.prev = prevNode
        } else if (this.tail) {
          this.tail = this.tail.prev
        }

        if (prevNode) {
          prevNode.next = nextNode
        } else if (this.head) {
          this.head = this.head.next
        }

        element = undefined
      } else {
        element = element.next
      }
    }
  }
}
