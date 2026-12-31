---
status: accepted
date: 2026-12-30
decision-makers: Daniel Dror
---

# Put the generation into the entity ID

## 1. Context and Problem Statement

`GenerationalContainer` uses the slot of a removed entity again, and counts how often. This count is the generation. Slot and generation together, the handle, tell an old entity from the new one in the same slot.

But `create_entity` only returned the slot. Components can still hold the ID of a removed entity, for example as the food an animal is eating, and then it led to whoever got the slot next. In three runs of zero with 600 ticks each, 46 newborns were eaten right after birth, because they got the slot of food that somebody was still eating.

How can an old ID never lead to another entity?

## 2. Decision Drivers

* An ID leads to the entity it was made for, or to nothing.
* Speed and memory stay the same or get better. Lookups run thousands of times per tick.
* The slots of removed entities are used again, so memory doesn't grow forever.
* A Rust version can use the same IDs later.

## 3. Considered Options

* Put the generation into the ID, and check it on every lookup
* Count IDs up, and keep entities and components in plain dicts
* Keep the slot as the ID, and clear every reference when an entity is removed

## 4. Decision Outcome

Chosen option: "Put the generation into the ID, and check it on every lookup", because the containers were built for this. The ID is now the whole handle, as one number: the slot in the lowest 28 bits, and the generation above them.

Plain dicts would be faster in Python. But they would replace the containers, which is a bigger decision than fixing the ID, so it is left for later.

### 4.1 Before and After

These are sequence diagrams, because the decision changes where an ID leads after its entity is gone.

#### 4.1.1 Before

```mermaid
sequenceDiagram
    participant Sheep
    participant ECS
    Sheep->>ECS: Bite plant 2
    ECS->>ECS: Remove plant 2, which is used up
    ECS->>ECS: Create a lamb in slot 2, with the ID 2
    Sheep->>ECS: Bite 2 again
    ECS-->>Sheep: The lamb
```

#### 4.1.2 After

```mermaid
sequenceDiagram
    participant Sheep
    participant ECS
    Sheep->>ECS: Bite plant 2
    ECS->>ECS: Remove plant 2, which is used up
    ECS->>ECS: Create a lamb in slot 2, with the ID 2 + generation 1
    Sheep->>ECS: Bite 2 again
    ECS-->>Sheep: Nothing
```

### 4.2 Consequences

* Good, because components can hold the ID of a removed entity without harm.
* Good, because a handle takes less memory as one number than as a pair. The peak is 9% lower in zero, and 14% lower in the engine benchmark.
* Neutral, because the check makes a lookup about 20 ns slower. Two small savings make up for it, so the benchmarks run as fast as before: `get_typed_component()` doesn't call `cast()` any more, and `GenerationalDict.keys()` doesn't build a pair for each key.
* Bad, because the ID of an entity in a used slot is a big number, such as 268435458.
* Bad, because an extreme crash leaves a bit more behind. If 99% of the entities die, the ECS keeps about 5% more memory than before.
* Bad, because more animals survive in zero, which makes its overpopulation worse.

### 4.3 Confirmation

New tests cover what the old IDs broke. In 20,000 random worlds, no old ID led to another entity. Seeded runs of zero end in the same state as before, up to the tick where the first slot is used again. Memory levels off when a million entities are born, and then half of them die and are born again, over and over.

## 5. Pros and Cons of the Options

### 5.1 Put the generation into the ID, and check it on every lookup

* Good, because the change is small, and the containers stay as they are.
* Good, because an ID still says where its entity is stored. [Bevy](https://docs.rs/bevy_ecs/latest/bevy_ecs/entity/index.html#entity-allocation), a Rust engine, builds its IDs this way.
* Bad, because the check is Python code that runs on every lookup.

### 5.2 Count IDs up, and keep entities and components in plain dicts

* Good, because an old ID isn't in the dict any more, so nothing has to be checked. In a trial, zero needed about 22% less CPU time and 20% less memory.
* Good, because memory stays flat here too, as a dict uses its space again.
* Bad, because it replaces the containers, and code that uses them directly has to change.
* Bad, because it only pays off in Python. In a Rust trial, finding an entity in slots with generations was about six times faster than in the standard hash map.

### 5.3 Keep the slot as the ID, and clear every reference when an entity is removed

* Good, because no old IDs are left at all.
* Bad, because tigen doesn't know which fields hold IDs, so it would have to search every component.

## 6. More Information

* The plan for a Rust version: [rust-ecs.md](../../rust-ecs.md)
