"""Lógica de negocio para el sistema de evaluación gamificada."""

from django.db.models import Max, Q

from apps.content.models import (
    Choice,
    Question,
    QuizAttempt,
    QuizAttemptAnswer,
    TopicEvaluationAttempt,
)
from apps.content.services.gamification_service import (
    award_quiz_attempt_xp,
    award_topic_exam_xp_and_skill,
)

# Preguntas por nivel: N1 y N2 = 5, N3 = 3
QUESTIONS_PER_LEVEL = {1: 5, 2: 5, 3: 3}

# Intentos máximos de evaluación por nivel
MAX_EVAL_ATTEMPTS = 3

# Porcentaje mínimo de preparación para recuperar un intento
PRACTICE_RECOVERY_THRESHOLD = 0.8  # 80%

# Evaluación final de tema: nº máximo de preguntas y umbral de aprobación
TOPIC_EXAM_QUESTION_COUNT = 10
TOPIC_PASS_THRESHOLD = 0.8  # 80%


def grade_guest_choices(question_queryset, answers_dict, pass_threshold=None):
    """Corrige preguntas públicas de una sesión invitada sin crear historial."""
    questions = {
        question.pk: question for question in question_queryset.filter(
            pk__in=answers_dict
        ).prefetch_related("choices")
    }
    if len(questions) != len(answers_dict) or not questions:
        raise ValueError("El cuestionario cambió. Inícialo nuevamente.")

    results = []
    for question_id, choice_id in answers_dict.items():
        question = questions[question_id]
        choices = list(question.choices.all())
        selected = next((choice for choice in choices if choice.pk == choice_id), None)
        if choice_id is not None and selected is None:
            raise ValueError("La alternativa no corresponde a la pregunta.")
        results.append({
            "question": question,
            "selected": selected,
            "correct_choice": next((choice for choice in choices if choice.is_correct), None),
            "is_correct": bool(selected and selected.is_correct),
            "explanation": question.explanation,
        })
    total = len(results)
    score = sum(result["is_correct"] for result in results)
    return {
        "total": total, "score": score, "percentage": round(100 * score / total),
        "passed": pass_threshold is not None and score / total >= pass_threshold,
    }, results


def get_quiz_config(resource):
    """Obtiene la configuración de evaluación/práctica del recurso o usa defaults globales."""
    try:
        if hasattr(resource, "quiz_config") and resource.quiz_config is not None:
            return resource.quiz_config
    except Exception:
        pass

    # Crear un objeto de fallback temporal con los defaults globales
    from apps.content.models.resource_quiz_config import default_quiz_counts

    class DefaultQuizConfig:
        counts = default_quiz_counts()
        pass_threshold = 1.0
        max_attempts = MAX_EVAL_ATTEMPTS
        recovery_rule = "practice_5_5"
        # Recursos sin config (legacy) conservan el bloqueo de "ya aprobaste".
        # La repetición de aprobadas es opt-in: se activa al configurar el
        # recurso vía el estudio (modelo default=True).
        allow_retake_passed = False
        autopublish = False

    return DefaultQuizConfig()


def get_questions_for_quiz(resource, level, mode, count=None):
    """Selecciona preguntas aleatorias publicadas para un quiz.

    Retorna una lista de Question con choices prefetched.
    """
    if count is None:
        config = get_quiz_config(resource)
        level_str = str(level)
        mode_key = "practice" if mode == "preparacion" else "eval"
        if level_str in config.counts and mode_key in config.counts[level_str]:
            count = config.counts[level_str][mode_key]["shown"]
        else:
            count = QUESTIONS_PER_LEVEL.get(level, 5)

    qs = Question.objects.filter(
        resource=resource,
        level=level,
        status="publicada",
        scope="",
    ).filter(
        Q(mode=mode) | Q(mode="ambas"),
    ).prefetch_related("choices")

    return list(qs.order_by("?")[:count])



def get_next_attempt_number(user, resource, level, mode):
    """Retorna el siguiente número de intento para un usuario/recurso/nivel/modo."""
    result = QuizAttempt.objects.filter(
        user=user,
        resource=resource,
        level=level,
        mode=mode,
    ).aggregate(max_num=Max("attempt_number"))
    return (result["max_num"] or 0) + 1


def get_attempts_info(user, resource, level):
    """Retorna información sobre intentos de evaluación de un nivel.

    Returns:
        dict con claves: used, remaining, max_reached, passed,
        best_score, can_recover.
    """
    config = get_quiz_config(resource)

    eval_attempts = QuizAttempt.objects.filter(
        user=user,
        resource=resource,
        level=level,
        mode="evaluacion",
    )
    used = eval_attempts.count()
    passed = eval_attempts.filter(passed=True).exists()
    best = eval_attempts.order_by("-score").first()
    best_score = best.score if best else 0

    level_str = str(level)
    if level_str in config.counts and "eval" in config.counts[level_str]:
        total = config.counts[level_str]["eval"]["shown"]
    else:
        total = QUESTIONS_PER_LEVEL.get(level, 5)

    max_att = config.max_attempts

    return {
        "used": used,
        "remaining": max(0, max_att - used),
        "max_reached": used >= max_att,
        "passed": passed,
        "best_score": best_score,
        "total": total,
        "can_recover": not passed and used >= max_att and _can_recover(
            user, resource, level
        ),
    }


def _can_recover(user, resource, level):
    """Verifica si la última preparación del nivel cumple las reglas de recuperación."""
    config = get_quiz_config(resource)

    if config.recovery_rule == "none":
        return False

    last_practice = (
        QuizAttempt.objects.filter(
            user=user,
            resource=resource,
            level=level,
            mode="preparacion",
        )
        .order_by("-created_at", "-id")
        .first()
    )
    if not last_practice or last_practice.total == 0:
        return False

    if config.recovery_rule == "practice_5_5":
        return last_practice.score == last_practice.total

    return (last_practice.score / last_practice.total) >= PRACTICE_RECOVERY_THRESHOLD



def recover_attempt(user, resource, level):
    """Recupera 1 intento de evaluación eliminando el último fallido.

    Solo funciona si _can_recover() es True.
    Retorna True si se recuperó, False si no se pudo.
    """
    if not _can_recover(user, resource, level):
        return False

    # Eliminar el último intento fallido para liberar espacio
    last_failed = (
        QuizAttempt.objects.filter(
            user=user,
            resource=resource,
            level=level,
            mode="evaluacion",
            passed=False,
        )
        .order_by("-created_at", "-id")
        .first()
    )
    if last_failed:
        last_failed.delete()
        return True
    return False


def submit_quiz(user, resource, level, mode, answers_dict):
    """Envía respuestas de un quiz y crea el intento.

    Args:
        answers_dict: dict {question_id: choice_id}

    Returns:
        QuizAttempt con answers ya creadas.

    Raises:
        ValueError: si se exceden los intentos o el quiz está bloqueado.
    """
    config = get_quiz_config(resource)
    level_str = str(level)
    if level_str in config.counts:
        mode_key = "practice" if mode == "preparacion" else "eval"
        if mode_key in config.counts[level_str]:
            total = config.counts[level_str][mode_key]["shown"]
        else:
            total = QUESTIONS_PER_LEVEL.get(level, 5)
    else:
        total = QUESTIONS_PER_LEVEL.get(level, 5)

    if mode == "evaluacion":
        info = get_attempts_info(user, resource, level)
        if info["passed"] and not config.allow_retake_passed:
            raise ValueError("Ya aprobaste este nivel.")
        if info["max_reached"] and not info["can_recover"]:
            raise ValueError(
                "Has alcanzado el máximo de intentos. "
                "Practica para recuperar un intento."
            )
        # Si puede recuperar, hacerlo automáticamente antes del nuevo intento
        if info["max_reached"] and info["can_recover"]:
            recover_attempt(user, resource, level)

    question_ids = list(answers_dict.keys())
    questions = {
        question.pk: question
        for question in Question.objects.filter(
            pk__in=question_ids,
            resource=resource,
            level=level,
            scope="",
        ).prefetch_related("choices")
    }
    valid_choice_ids = {
        choice.pk
        for question in questions.values()
        for choice in question.choices.all()
    }

    attempt_number = get_next_attempt_number(user, resource, level, mode)
    score = 0
    answer_objects = []

    for question_id, choice_id in answers_dict.items():
        question = questions.get(question_id)
        if not question:
            continue

        if choice_id is None:
            is_correct = False
            choice = None
        elif choice_id not in valid_choice_ids:
            is_correct = False
            choice = None
        else:
            try:
                choice = question.choices.get(pk=choice_id)
                is_correct = choice.is_correct
            except Choice.DoesNotExist:
                is_correct = False
                choice = None

        if is_correct:
            score += 1

        answer_objects.append(
            QuizAttemptAnswer(
                question_id=question_id,
                selected_choice=choice,
                is_correct=is_correct,
            )
        )

    # Para aprobar: se calcula en base al pass_threshold (porcentaje mínimo de respuestas correctas)
    passed = (score / total) >= config.pass_threshold if (mode == "evaluacion" and total > 0) else False

    attempt = QuizAttempt.objects.create(
        user=user,
        resource=resource,
        level=level,
        mode=mode,
        score=score,
        total=total,
        passed=passed,
        attempt_number=attempt_number,
    )

    for answer in answer_objects:
        answer.attempt = attempt
    QuizAttemptAnswer.objects.bulk_create(answer_objects)
    award_quiz_attempt_xp(attempt)

    return attempt



def get_resource_mastery(user, resource):
    """Retorna el dominio de un usuario sobre un recurso.

    Returns:
        dict con claves: max_level_passed (0-3), stars, levels_info.
    """
    levels_info = {}
    max_level_passed = 0

    for level in (1, 2, 3):
        info = get_attempts_info(user, resource, level)
        levels_info[level] = info
        if info["passed"]:
            max_level_passed = level

    return {
        "max_level_passed": max_level_passed,
        "stars": max_level_passed,  # 1 star per level passed
        "levels_info": levels_info,
    }


# ---------------------------------------------------------------------------
# Evaluación final por tema (Fase 7)
# ---------------------------------------------------------------------------


def _topic_exam_question_qs(topic):
    """Preguntas publicadas de evaluación de los recursos publicados del tema."""
    return (
        Question.objects.filter(
            resource__topic=topic,
            resource__is_published=True,
            status="publicada",
            scope="",
        )
        .filter(Q(mode="evaluacion") | Q(mode="ambas"))
    )


def get_topic_exam_question_count(topic):
    """Número de preguntas disponibles para la evaluación final del tema."""
    return _topic_exam_question_qs(topic).count()


def get_topic_exam_questions(topic, count=None):
    """Selecciona preguntas aleatorias para la evaluación final del tema."""
    if count is None:
        count = TOPIC_EXAM_QUESTION_COUNT
    qs = _topic_exam_question_qs(topic).prefetch_related("choices")
    return list(qs.order_by("?")[:count])


def grade_guest_topic_exam(topic, answers_dict):
    return grade_guest_choices(_topic_exam_question_qs(topic), answers_dict, TOPIC_PASS_THRESHOLD)


def _topic_brilliance(percentage):
    """Nivel de brillo del tema aprobado según la mejor nota (0-3)."""
    if percentage >= 100:
        return 3
    if percentage >= 90:
        return 2
    if percentage >= int(TOPIC_PASS_THRESHOLD * 100):
        return 1
    return 0


def get_next_topic_attempt_number(user, topic):
    """Siguiente número de intento de la evaluación final del tema."""
    result = TopicEvaluationAttempt.objects.filter(
        user=user, topic=topic
    ).aggregate(max_num=Max("attempt_number"))
    return (result["max_num"] or 0) + 1


def get_topic_exam_info(user, topic):
    """Estado de la evaluación final de un tema para un usuario.

    Returns:
        dict con: available_questions, has_exam, used, passed,
        best_percentage, brilliance, threshold.
    """
    available = get_topic_exam_question_count(topic)
    info = {
        "available_questions": available,
        "has_exam": available > 0,
        "used": 0,
        "passed": False,
        "best_percentage": 0,
        "brilliance": 0,
        "threshold": int(TOPIC_PASS_THRESHOLD * 100),
    }
    if not user.is_authenticated:
        return info

    attempts = TopicEvaluationAttempt.objects.filter(user=user, topic=topic)
    info["used"] = attempts.count()
    info["passed"] = attempts.filter(passed=True).exists()
    best = attempts.order_by("-percentage").first()
    info["best_percentage"] = best.percentage if best else 0
    info["brilliance"] = _topic_brilliance(info["best_percentage"]) if info["passed"] else 0
    return info


def submit_topic_exam(user, topic, answers_dict):
    """Califica y registra un intento de evaluación final del tema.

    Args:
        answers_dict: dict {question_id: choice_id|None}

    Returns:
        (TopicEvaluationAttempt, results) donde results es una lista de dicts
        {question, selected, correct_choice, is_correct, explanation}.
    """
    question_ids = list(answers_dict.keys())
    questions = {
        question.pk: question
        for question in Question.objects.filter(
            pk__in=question_ids,
            resource__topic=topic,
            scope="",
        ).prefetch_related("choices")
    }

    score = 0
    results = []
    for question_id, choice_id in answers_dict.items():
        question = questions.get(question_id)
        if not question:
            continue

        choices = list(question.choices.all())
        correct_choice = next((c for c in choices if c.is_correct), None)
        # selected solo es válido si la alternativa pertenece a la pregunta
        selected = None
        if choice_id is not None:
            selected = next((c for c in choices if c.pk == choice_id), None)
        is_correct = bool(selected and selected.is_correct)
        if is_correct:
            score += 1

        results.append({
            "question": question,
            "selected": selected,
            "correct_choice": correct_choice,
            "is_correct": is_correct,
            "explanation": question.explanation,
        })

    total = len(results)
    passed = total > 0 and (score / total) >= TOPIC_PASS_THRESHOLD
    percentage = round(score / total * 100) if total else 0

    attempt = TopicEvaluationAttempt.objects.create(
        user=user,
        topic=topic,
        score=score,
        total=total,
        percentage=percentage,
        passed=passed,
        attempt_number=get_next_topic_attempt_number(user, topic),
    )
    award_topic_exam_xp_and_skill(attempt)
    return attempt, results
