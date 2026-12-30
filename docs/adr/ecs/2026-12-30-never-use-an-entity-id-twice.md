---
status: accepted
date: 2026-12-30
decision-makers: Daniel Dror
---

# Never use an entity ID twice

## 1. Context and Problem Statement

tigen gave the ID of a removed entity to a new one. Components can still hold that ID, for example as the food an animal is eating or as its mate, and then it leads to a stranger. In three runs of zero with 600 ticks each, 46 newborns were eaten right after birth, because they got the ID of food that somebody was still eating.

`GenerationalContainer` was meant to prevent this. It counts how often each slot was used, and returns that number, the generation, together with the slot. But `create_entity` only kept the slot.

How can an old ID never lead to another entity, without making tigen slower?

## 2. Decision Drivers

* An ID leads to the entity it was made for, or to nothing.
* Performance comes first. Lookups and loops run thousands of times per tick.
* Systems can add and remove entities while a loop runs. New ones wait for the next loop.
* A Rust version can follow the same rule later.

## 3. Considered Options

* Count IDs up, and keep entities and components in plain dicts
* Keep the slots, and put the generation into the ID
* Keep reusing IDs, and clear every reference when an entity is removed

## 4. Decision Outcome

Chosen option: "Count IDs up, and keep entities and components in plain dicts", because it is safe without any checks. The ID of a removed entity isn't in the dict any more, so it finds nothing. It is also the fastest option, because Python looks up a dict much faster than our own container.

### 4.1 Before and After

These are sequence diagrams, because the decision changes where an ID leads after its entity is gone.

#### 4.1.1 Before

```mermaid
sequenceDiagram
    participant Sheep
    participant ECS
    Sheep->>ECS: Bite plant 2
    ECS->>ECS: Remove plant 2, which is used up
    ECS->>ECS: Create a lamb in the free slot, as 2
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
    ECS->>ECS: Create a lamb with the next ID, 5
    Sheep->>ECS: Bite 2 again
    ECS-->>Sheep: Nothing
```

### 4.2 Consequences

* Good, because components can hold the ID of a removed entity without harm.
* Good, because a loop can't meet an entity that was created while it runs.
* Good, because zero needs about 22% less CPU time, and the engine benchmark about 27% less.
* Neutral, because every loop now copies the IDs first. The containers were added in milestone 0.2 to avoid such copies, but walking their slots takes longer: a loop over 10,000 entities went from 0.77 ms to 0.20 ms.
* Bad, because code that used the containers of the ECS directly, for example with `smart_enumerate()`, has to change.
* Bad, because more animals survive in zero, which makes its overpopulation worse.

### 4.3 Confirmation

New tests cover what the old IDs broke: lookups, loops, and animals that eat. In 20,000 random worlds, lookups and loops matched a simple model. Seeded runs of zero end in the same state as before, up to the tick where the first ID used to be given out again.

## 5. Pros and Cons of the Options

### 5.1 Count IDs up, and keep entities and components in plain dicts

* Good, because there is nothing to check on a lookup.
* Good, because it needs less code.
* Bad, because IDs keep growing, so an ID can't be a position in a list.

### 5.2 Keep the slots, and put the generation into the ID

* Good, because an ID still says where its entity is stored. [Bevy](https://docs.rs/bevy_ecs/latest/bevy_ecs/entity/index.html#entity-allocation), a Rust engine, builds its IDs this way.
* Bad, because every lookup has to compare the generation, which is slow in Python. In a trial, zero needed 11% more CPU time.
* Bad, because loops need their own check, or they still meet entities that were created while they run.

### 5.3 Keep reusing IDs, and clear every reference when an entity is removed

* Good, because no old IDs are left at all.
* Bad, because tigen doesn't know which fields hold IDs, so it would have to search every component.

## 6. More Information

* What this means for a Rust version: [rust-ecs.md](../../rust-ecs.md)
