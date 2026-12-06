from fastapi import HTTPException, status


class AppError(HTTPException):
    def __init__(self, status_code: int, message: str, code: str = "error") -> None:
        super().__init__(status_code=status_code, detail={"code": code, "message": message})


def not_found(entity: str = "Data") -> AppError:
    return AppError(status.HTTP_404_NOT_FOUND, f"{entity} tidak ditemukan", "not_found")


def forbidden(message: str = "Anda tidak memiliki akses untuk tindakan ini") -> AppError:
    return AppError(status.HTTP_403_FORBIDDEN, message, "forbidden")


def bad_request(message: str, code: str = "bad_request") -> AppError:
    return AppError(status.HTTP_400_BAD_REQUEST, message, code)


def conflict(message: str) -> AppError:
    return AppError(status.HTTP_409_CONFLICT, message, "conflict")
