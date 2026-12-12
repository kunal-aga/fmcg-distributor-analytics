"""Excerpts from build 1's Chainlit app (ui/app.py, about 1,300 lines), kept for the problems they solved.

The full app also handled sign-in, settings, voice input and output, charts and the data-refresh button; those are
described in the build 1 README instead. The excerpts are verbatim apart from indentation: they will not run alone.

1. Human clarification: when the agent paused with a LangGraph interrupt (which customer or product, sales or
   purchases, what kind of entity, or a free-text question), the app showed buttons or a text prompt and resumed
   the graph with the answer. One pause per turn, 20-second timeout.
2. Memory the user can see and edit: /memory lists the facts the memory-extraction node saved for this user, each
   with a Forget button, because extraction sometimes saved wrong facts.
"""

# ── 1. Human clarification (inside on_message) ────────────────────────────────

async def on_message_clarification_loop(result, thread_id, user_id, response_language, enable_charts, show_skill_updates,
                                        progress_msg, progress_by_call, saw_skill_progress, skill_call_offset):
        # ── HITL interrupt-resume loop ──────────────────────────────────────
    while result.get("__interrupted__"):
        idata = result["interrupt_data"] or {}
        resume: str | None = None

        if idata.get("type") == "entity_choice":
            options = idata.get("options", [])
            actions = [
                cl.Action(name=str(o["id"]), label=_entity_option_label(o), payload=o)
                for o in options
            ]
            res = await cl.AskActionMessage(
                content=idata.get("question", "Which entity did you mean?"),
                actions=actions,
                timeout=20,
            ).send()
            if res and isinstance(res.get("payload"), dict):
                chosen_id = res["payload"].get("id")
                resume = str(chosen_id) if chosen_id is not None else None
            else:
                resume = None

        elif idata.get("type") == "category_choice":
            options = idata.get("options", ["sales", "purchases", "both"])
            actions = [
                cl.Action(name=o, label=o.capitalize(), payload={"value": o})
                for o in options
            ]
            res = await cl.AskActionMessage(
                content=idata.get("question", "Did you mean sales, purchases, or both?"),
                actions=actions,
                timeout=20,
            ).send()
            resume = res["payload"]["value"] if res else None

        elif idata.get("type") == "entity_unknown":
            res = await cl.AskActionMessage(
                content="What are you looking for?",
                actions=[
                    cl.Action(name="customer", label="Customer", payload={"value": "customer"}),
                    cl.Action(name="supplier", label="Supplier", payload={"value": "supplier"}),
                    cl.Action(name="product", label="Product", payload={"value": "product"}),
                ],
                timeout=20,
            ).send()
            resume = res["payload"]["value"] if res else None

        elif idata.get("type") == "clarification":
            res = await cl.AskUserMessage(
                content=idata.get("question", "Could you clarify your question?"),
                timeout=20,
            ).send()
            resume = res["output"] if res else None

        if not resume:
            if show_skill_updates and progress_msg is not None and not saw_skill_progress:
                progress_msg.content = "Skill updates:\n\n_No skill calls for this request._"
                await progress_msg.update()
            await cl.Message(
                content="I did not receive a response in time, so I ended this request. Please start a new question when you are ready."
            ).send()
            return

        try:
            result, answer_already_sent, progress_msg, progress_by_call, saw_skill_progress, skill_call_offset = await _run_query_with_stream(
                None,
                thread_id,
                user_id,
                response_language,
                enable_charts,
                show_skill_updates,
                resume_value=resume,
                progress_msg=progress_msg,
                progress_by_call=progress_by_call,
                saw_skill_progress=saw_skill_progress,
                skill_call_offset=skill_call_offset,
            )
        except Exception as e:
            logger.exception("Agent error during HITL resume")
            await cl.Message(content=f"Sorry, something went wrong: {e}").send()
            return
    # ── End HITL loop ───────────────────────────────────────────────────



# ── 2. Memory the user can see and edit ───────────────────────────────────────

async def on_message_memory_command(message, user_id):
    # ── /memory slash command ──────────────────────────────────────────────────
    if message.content.strip().lower() == "/memory":
        # Query Cosmos directly for stored facts
        items = _query_user_memories(user_id)
        
        if not items:
            await cl.Message(content="No memories stored yet. They are extracted automatically after conversations.").send()
            return

        actions = []
        lines = ["**Stored memories** (I use these to personalise your answers):\n"]
        for doc in items:
            fact = doc.get("fact", "")
            extracted_at = doc.get("extracted_at", "")
            date_str = f" _(saved {extracted_at[:10]})_" if extracted_at else ""
            lines.append(f"- {fact}{date_str}")
            actions.append(cl.Action(
                name="forget_memory",
                label=f"Forget: {fact[:50]}{'…' if len(fact) > 50 else ''}",
                description=f"Remove this memory: {fact}",
                payload={"memory_id": doc["id"], "user_id": user_id},
            ))
        await cl.Message(content="\n".join(lines), actions=actions).send()
        return
    # ──────────────────────────────────────────────────────────────────────────



def _query_user_memories(user_id: str) -> list[dict]:
    """Query all active preference facts for a user from Cosmos."""
    try:
        conn_str = config.COSMOS_DB_CONNECTION_STRING
        if not conn_str:
            return []
        
        client = CosmosClient.from_connection_string(conn_str)
        db = client.get_database_client(config.COSMOS_DB_DATABASE)
        container = db.get_container_client(config.COSMOS_MEMORIES_CONTAINER)
        
        items = list(container.query_items(
            query=(
                "SELECT * FROM c "
                "WHERE c.userId = @uid "
                "AND c.status = 'active' "
                "AND (NOT IS_DEFINED(c.type) OR c.type != 'lang_pref') "
                "ORDER BY c.extracted_at DESC"
            ),
            parameters=[{"name": "@uid", "value": user_id}]
        ))
        return items
    except Exception as e:
        logger.warning("_query_user_memories: [%s] failed: %s", user_id, e)
        return []


def _delete_user_memory(user_id: str, memory_id: str) -> None:
    """Delete a single memory fact from Cosmos."""
    try:
        conn_str = config.COSMOS_DB_CONNECTION_STRING
        if not conn_str:
            return
        
        client = CosmosClient.from_connection_string(conn_str)
        db = client.get_database_client(config.COSMOS_DB_DATABASE)
        container = db.get_container_client(config.COSMOS_MEMORIES_CONTAINER)
        
        container.delete_item(memory_id, partition_key=user_id)
        logger.info("_delete_user_memory: [%s] deleted memory_id='%s'", user_id, memory_id)
    except Exception as e:
        logger.debug("_delete_user_memory: [%s] delete failed (may already be gone): %s", user_id, e)


@cl.action_callback("forget_memory")
async def on_forget_memory(action: cl.Action):
    """Delete a single memory fact from Cosmos."""
    memory_id: str = action.payload.get("memory_id", "")
    user_id: str = action.payload.get("user_id", "admin")

    # Delete from Cosmos
    _delete_user_memory(user_id, memory_id)
    await cl.Message(content="🗑 Memory forgotten.").send()
